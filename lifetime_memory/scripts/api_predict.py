"""Run an OpenAI-compatible chat model over a prompts file (dev ids only), standard library only.

Reads OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL, OPENAI_MAX_RETRIES from the environment,
or from the git-ignored env file in the project root if not already set. The key is sent only
in the Authorization header and is never printed or written.

Output rows match the vLLM runs: {"id", "text", "top"} where "top" is the first-token
top-20 log-probabilities when the endpoint returns them (else {} and the readout parses "text").
Appends to --out and skips ids already there, so a stopped run resumes.

Usage:
  python scripts/api_predict.py --list-models
  python scripts/api_predict.py --prompts P --out O --price-in 0.27 --price-out 1.10 --cap 2.0 [--dry-run]
Prices are USD per million tokens. Spend is counted from the usage the endpoint returns;
the run stops once the next batch could pass --cap.
"""
import argparse
import json
import os
import pathlib
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
NEEDED = ("OPENAI_BASE_URL", "OPENAI_API_KEY", "OPENAI_MODEL")


def load_env_file():
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


def cfg():
    load_env_file()
    missing = [k for k in NEEDED if not os.environ.get(k)]
    return missing, {
        "base": os.environ.get("OPENAI_BASE_URL", "").rstrip("/"),
        "model": os.environ.get("OPENAI_MODEL", ""),
        "retries": int(os.environ.get("OPENAI_MAX_RETRIES", "5") or 5),
    }


def request(c, path, body=None):
    url = c["base"] + path
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"], "Content-Type": "application/json"}
    last = None
    for attempt in range(c["retries"] + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:300].decode(errors='replace')}"
            if e.code not in (408, 409, 429) and e.code < 500:
                break
        except (urllib.error.URLError, TimeoutError) as e:
            last = f"network: {e}"
        time.sleep(min(60, 2 ** attempt))
    raise RuntimeError(last)


TIER = "asap"
LOGPROBS = True
NO_REASONING = False


def body_for(c, prompt):
    return {"model": c["model"], "messages": [{"role": "user", "content": prompt}],
            "temperature": 0, "max_tokens": 8,
            "metadata": {"completion_window": TIER},
            **({"logprobs": True, "top_logprobs": 20} if LOGPROBS else {}),
            **({"reasoning_effort": "none"} if NO_REASONING else {})}


def parse(resp):
    ch = resp["choices"][0]
    text = (ch.get("message") or {}).get("content") or ""
    top = {}
    content = ((ch.get("logprobs") or {}).get("content")) or []
    if content:
        top = {t["token"]: t["logprob"] for t in content[0].get("top_logprobs", [])}
    u = resp.get("usage") or {}
    return text, top, u.get("prompt_tokens", 0), u.get("completion_tokens", 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list-models", action="store_true")
    ap.add_argument("--allow-test", action="store_true", help="keep test-split ids (model replies only; scoring stays behind --final)")
    ap.add_argument("--prompts")
    ap.add_argument("--out")
    ap.add_argument("--prefix", action="append", default=[], help="keep only ids with this prefix (repeatable)")
    ap.add_argument("--price-in", type=float, help="USD per million input tokens")
    ap.add_argument("--price-out", type=float, help="USD per million output tokens")
    ap.add_argument("--cap", type=float, default=2.0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0, help="first N prompts only (pilot)")
    ap.add_argument("--dry-run", action="store_true", help="no network call; print plan and estimate")
    ap.add_argument("--model", help="override OPENAI_MODEL (use the id --list-models returns)")
    ap.add_argument("--tier", default="asap", choices=["asap", "balanced"],
                    help="service tier, sent as metadata.completion_window")
    ap.add_argument("--no-logprobs", action="store_true",
                    help="omit logprobs (endpoint rejects them); the readout parses the reply text")
    ap.add_argument("--no-reasoning", action="store_true",
                    help="send reasoning_effort=none so a reasoning model answers directly")
    a = ap.parse_args()
    global TIER, LOGPROBS, NO_REASONING
    NO_REASONING = a.no_reasoning
    TIER = a.tier
    LOGPROBS = not a.no_logprobs

    missing, c = cfg()
    if a.model:
        c["model"] = a.model
    if a.list_models:
        if missing:
            sys.exit("missing variables: " + ", ".join(missing))
        for m in request(c, "/models").get("data", []):
            print(m.get("id"), json.dumps({k: v for k, v in m.items() if k not in ("id", "object")})[:300])
        return

    rows = [json.loads(l) for l in open(a.prompts)]
    if not a.allow_test:
        rows = [r for r in rows if "-test-" not in r["id"]]  # dev only unless --allow-test; scoring of the test split stays behind --final
    if a.prefix:
        rows = [r for r in rows if any(r["id"].startswith(p) for p in a.prefix)]
    done = set()
    if a.out and os.path.exists(a.out):
        done = {json.loads(l)["id"] for l in open(a.out)}
    todo = [r for r in rows if r["id"] not in done]
    if a.limit:
        todo = todo[: a.limit]
    est_in = sum(len(r["prompt"]) for r in todo) / 4 + 15 * len(todo)  # ~4 chars/token + chat overhead
    est_out = 8 * len(todo)
    print(f"model={c['model'] or '?'} tier={TIER} base={c['base'] or '?'} prompts={len(todo)} (skipped {len(done)} done)")
    print(f"tokens est: in {est_in:,.0f}, out {est_out:,.0f}")
    if a.price_in is not None and a.price_out is not None:
        print(f"cost est: ${est_in / 1e6 * a.price_in + est_out / 1e6 * a.price_out:.3f} (cap ${a.cap:.2f})")
    print("variables present:", "all" if not missing else "missing " + ", ".join(missing))
    if a.dry_run:
        print("dry run: no call made")
        return
    if missing:
        sys.exit("missing variables: " + ", ".join(missing))
    if a.price_in is None or a.price_out is None:
        sys.exit("--price-in and --price-out are required for a real run (look them up first)")

    lock = threading.Lock()
    spent = [0.0, 0, 0]  # usd, in tokens, out tokens
    stop = threading.Event()
    per_call_max = (600 / 1e6) * a.price_in + (8 / 1e6) * a.price_out
    out = open(a.out, "a")

    def one(r):
        if stop.is_set():
            return
        with lock:
            if spent[0] + per_call_max * a.workers > a.cap:
                stop.set()
                return
        try:
            text, top, ti, to = parse(request(c, "/chat/completions", body_for(c, r["prompt"])))
        except Exception as e:  # recorded, not fatal; rerun resumes
            print("fail", r["id"], str(e)[:200], file=sys.stderr)
            return
        with lock:
            spent[0] += ti / 1e6 * a.price_in + to / 1e6 * a.price_out
            spent[1] += ti
            spent[2] += to
            out.write(json.dumps({"id": r["id"], "text": text, "top": top}) + "\n")
            out.flush()

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, todo))
    out.close()
    n = sum(1 for _ in open(a.out))
    print(f"wrote {n} rows to {a.out}; stopped at cap: {stop.is_set()}")
    print(f"Spend: ${spent[0]:.4f} ({spent[1]:,} in / {spent[2]:,} out tokens, model {c['model']})")


if __name__ == "__main__":
    main()
