from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
import re
import tomllib


def merge(left: dict, right: dict) -> dict:
    out = deepcopy(left)
    for k, v in right.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else deepcopy(v)
    return out


def load_config(path: str | Path, seen: set | None = None) -> dict:
    path = Path(path).resolve()
    seen = set() if seen is None else seen
    if path in seen:
        raise ValueError("Cyclic config inheritance")
    seen.add(path)
    raw = tomllib.loads(path.read_text())
    parent = raw.pop("extends", None)
    result = merge(load_config(path.parent / parent, seen), raw) if parent else raw
    if "models" not in result or "reader" not in result["models"]:
        raise ValueError("Config needs [models.reader]")
    for name in result["models"]:
        resolve_model(result, name)
    exp = result.get("experiment", {})
    if exp.get("integration", "inject") not in {"inject", "tool"}:
        raise ValueError("integration must be inject or tool")
    if exp.get("extraction", "llm") not in {"llm", "structured"}:
        raise ValueError("extraction must be llm or structured")
    if exp.get("planner", "rules") not in {"rules", "llm"}:
        raise ValueError("planner must be rules or llm")
    if exp.get("planner_fallback", "none") not in {"none", "rules"}:
        raise ValueError("planner_fallback must be none or rules")
    from .extract import EXTRACT_PROMPTS
    if exp.get("extraction_prompt", "default") not in EXTRACT_PROMPTS:
        raise ValueError("extraction_prompt must be one of " + ", ".join(EXTRACT_PROMPTS))
    from .memory import RETRIEVAL_MODES
    if exp.get("retrieval", "standard") not in RETRIEVAL_MODES:
        raise ValueError("retrieval must be one of " + ", ".join(RETRIEVAL_MODES))
    if type(exp.get("keep_unfinished_text", False)) is not bool:
        raise ValueError("keep_unfinished_text must be true or false")
    if int(exp.get("memory_tokens", 2048)) < 32:
        raise ValueError("memory_tokens must be >=32")
    from .variants import ACTION_VARIANTS, VARIANTS
    allowed = dict.fromkeys(VARIANTS + ACTION_VARIANTS)
    if exp.get("reader_variant", "baseline") not in allowed:
        raise ValueError("reader_variant must be one of " + ", ".join(allowed))
    return result


def resolve_model(config: dict, name: str, seen: set | None = None) -> dict:
    seen = set() if seen is None else seen
    if name in seen:
        raise ValueError("Cyclic model inheritance")
    seen.add(name)
    item = deepcopy(config["models"].get(name, {"copy_from": "reader"}))
    parent = item.pop("copy_from", None)
    return merge(resolve_model(config, parent, seen), item) if parent else item


def load_env(path: str | Path) -> None:
    """Explicit dotenv loading only. Existing exported values take precedence; no shell eval."""
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)", line)
        if not match:
            raise ValueError("Unsupported dotenv line; use KEY=value")
        key, value = match.groups()
        if value[:1] in {"'", '"'}:
            if len(value) < 2 or value[-1] != value[0]:
                raise ValueError("Unclosed dotenv quote")
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        os.environ.setdefault(key, value)


def endpoint(settings: dict) -> tuple[str, str, dict[str, str]]:
    if settings.get("kind") == "mock":
        return "mock://offline", "mock", {}
    url = os.environ.get(settings.get("base_url_env", ""), settings.get("base_url", ""))
    model = os.environ.get(settings.get("model_env", ""), settings.get("model", ""))
    if not url or not model:
        raise ValueError("Missing endpoint/model environment variable; run doctor with --env-file")
    from urllib.parse import urlsplit
    parsed = urlsplit(url)
    if parsed.scheme not in {"https", "http"} or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Endpoint must be an HTTP(S) URL without embedded credentials/query")
    headers = {"Content-Type": "application/json"}
    key_env = settings.get("api_key_env")
    if key_env:
        key = os.environ.get(key_env)
        if not key:
            raise ValueError(f"Required environment variable is not set: {key_env}")
        headers["Authorization"] = "Bearer " + key
    for header, env in settings.get("headers_env", {}).items():
        if env not in os.environ:
            raise ValueError(f"Required environment variable is not set: {env}")
        headers[header] = os.environ[env]
    url = url.rstrip('/')
    if url.endswith('/chat/completions'):
        url = url[:-len('/chat/completions')]
    return url, model, headers
