from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import endpoint
from .tokens import TokenCounter
from .types import BudgetExceeded, Completion, ContextTooLong, Usage, digest


class Cache:
    """Local private request cache. Contains histories/responses, never auth headers."""
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
        self.db.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL)')

    def get(self, key: str):
        with self.lock:
            row = self.db.execute('SELECT value FROM cache WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, value):
        with self.lock, self.db:
            self.db.execute('INSERT OR REPLACE INTO cache VALUES (?,?)', (key, json.dumps(value)))

    def delete(self, key: str):
        with self.lock, self.db:
            self.db.execute('DELETE FROM cache WHERE key=?', (key,))


class Client:
    def __init__(self, cache: Cache, counter: TokenCounter, budget: dict | None = None, transport=None):
        self.cache, self.counter = cache, counter
        self.budget = budget or {}
        self.attempts = 0
        self.reserved_tokens = 0
        self.physical_usage = Usage()
        self.logical_usage = Usage()
        self.cache_hits = 0
        self.extraction_reports = []
        self.transport = transport or self._http
        self.lock = threading.RLock()

    @staticmethod
    def _http(url, headers, payload, timeout):
        req = Request(url + '/chat/completions', json.dumps(payload).encode(), headers)
        with urlopen(req, timeout=timeout) as response:
            return json.load(response)

    def complete(self, settings: dict, messages: list, *, role: str, tools=None, nonce=0) -> Completion:
        url, model, headers = endpoint(settings)
        max_output = int(settings.get('max_tokens', 256))
        payload = dict(model=model, messages=messages, temperature=settings.get('temperature', 0),
                       max_tokens=max_output)
        if tools:
            payload['tools'] = tools
        # Extra provider arguments cannot replace the common prompt/model contract.
        extra = settings.get('extra_body', {})
        if set(extra) & set(payload):
            raise ValueError('extra_body cannot override model/messages/generation settings')
        payload.update(extra)
        input_estimate = self.counter.messages(messages, tools)
        if input_estimate + max_output > int(settings.get('context_window', 32768)):
            raise ContextTooLong('Estimated prompt + output exceeds configured context_window; no truncation performed')
        key = digest(dict(namespace=settings.get('cache_namespace', ''), endpoint=url, payload=payload,
                          role=role, nonce=nonce, protocol='canvas-chat-v1'))
        cached = self.cache.get(key)
        if cached:
            usage = Usage(**cached['usage'])
            with self.lock:
                self.cache_hits += 1
                self.logical_usage += usage
            return Completion(cached['message'], usage, cached['finish_reason'], True, key)
        retries = int(settings.get('retries', 2))
        for attempt in range(retries + 1):
            reserve = input_estimate + max_output
            with self.lock:
                if self.attempts >= int(self.budget.get('max_api_attempts', 10000)):
                    raise BudgetExceeded('Physical API-attempt limit reached; rerun to resume with a larger invocation budget')
                if self.reserved_tokens + reserve > int(self.budget.get('max_reserved_tokens', 10000000)):
                    raise BudgetExceeded('Estimated token reservation limit reached; not a provider billing guarantee')
                self.attempts += 1
                self.reserved_tokens += reserve  # Includes retries, conservatively, even on failures.
            try:
                if settings.get('kind') == 'mock':
                    from .mock import respond
                    raw = respond(payload, role)
                else:
                    raw = self.transport(url, headers, payload, float(settings.get('timeout', 120)))
                choice = raw['choices'][0]
                message = choice['message']
                reported = raw.get('usage') or {}
                missing = 'prompt_tokens' not in reported or 'completion_tokens' not in reported
                usage = Usage(int(reported.get('prompt_tokens', input_estimate)),
                    int(reported.get('completion_tokens', self.counter.count(json.dumps(message)))),
                    1, int(missing), int(missing or settings.get('kind') == 'mock'))
                with self.lock:
                    self.physical_usage += usage
                    self.logical_usage += usage
                result = dict(message=message, usage=asdict(usage), finish_reason=choice.get('finish_reason', 'unknown'))
                # A reader response with neither text nor tool calls is not
                # usable. Do not make a transient failure permanent via cache.
                if role != 'reader' or message.get('content') or message.get('tool_calls'):
                    self.cache.put(key, result)
                return Completion(message, usage, result['finish_reason'], cache_key=key)
            except HTTPError as exc:
                retryable = exc.code in {408, 429, 500, 502, 503, 504}
                if not retryable or attempt == retries:
                    # Never print raw provider errors, request headers, or credential-bearing URLs.
                    raise RuntimeError(f'Chat API HTTP {exc.code}; check endpoint, model, credentials and provider logs') from None
            except (URLError, TimeoutError, ConnectionError):
                if attempt == retries:
                    raise RuntimeError('Chat API connection/timeout failure; attempts counted') from None
            if attempt < retries:
                time.sleep(min(2 ** attempt, 8))
        raise RuntimeError('Unreachable retry state')


def content(completion: Completion) -> str:
    value = completion.message.get('content')
    if isinstance(value, list):
        return '\n'.join(x.get('text', '') for x in value if isinstance(x, dict))
    if not isinstance(value, str):
        if completion.finish_reason in {'length', 'max_tokens'}:
            raise ValueError('Model exhausted its output allowance before returning final answer text. '
                             'Disable reasoning or increase the output cap in the model configuration.')
        raise ValueError('Missing text response (possibly provider refusal)')
    return value


def json_response(completion: Completion) -> dict:
    if completion.finish_reason not in {'stop', 'end_turn'}:
        raise ValueError('Structured response incomplete; reduce extraction chunk size or increase output cap')
    text = content(completion).strip()
    if text.startswith('```'):
        text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError('Expected a JSON object')
    return value
