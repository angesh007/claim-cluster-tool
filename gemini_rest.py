"""
gemini_rest.py — minimal Gemini generateContent client over the REST API.

Pure stdlib (urllib), same approach as the embedding calls in build_clusters.py,
so the report scripts need no pip installs. Reads GEMINI_API_KEY from .env.
"""

from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# USD per 1M tokens (Gemini API list price, prompts <= 200k tokens).
# Thinking tokens bill as output. Used only for the cost estimate in reports.
PRICES = {
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
}


def load_dotenv(path: str = os.path.join(HERE, ".env")) -> None:
    """KEY=VALUE lines into os.environ; a non-empty env var wins; strips inline # comments
    (same rules as storage._load_env, so whichever loads first sets the same values)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.split(" #")[0].split("\t#")[0].strip()
            if val.startswith("#"):
                val = ""
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            if key and not os.environ.get(key):
                os.environ[key] = val


def ssl_context() -> ssl.SSLContext:
    """Verifying TLS context that works on a stock macOS python.org build."""
    for cand in (os.environ.get("SSL_CERT_FILE"), os.environ.get("REQUESTS_CA_BUNDLE")):
        if cand and os.path.exists(cand):
            return ssl.create_default_context(cafile=cand)
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    if os.path.exists("/etc/ssl/cert.pem"):
        return ssl.create_default_context(cafile="/etc/ssl/cert.pem")
    return ssl.create_default_context()


class Gemini:
    def __init__(self, model: str, thinking_budget: int | None = None):
        load_dotenv()
        self.key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        if not self.key:
            raise EnvironmentError("GEMINI_API_KEY not set in environment / .env")
        self.model = model
        self.thinking_budget = thinking_budget
        self.ctx = ssl_context()
        self.usage = {"calls": 0, "prompt_tokens": 0, "output_tokens": 0, "thinking_tokens": 0}

    def generate(self, prompt: str, schema: dict | None = None, temperature: float = 0.3,
                 retries: int = 4, max_output_tokens: int | None = None) -> str:
        """Return the reply text. With `schema`, the reply is constrained to that JSON shape."""
        cfg: dict = {"temperature": temperature}
        if max_output_tokens:
            cfg["maxOutputTokens"] = max_output_tokens
        if schema:
            cfg["responseMimeType"] = "application/json"
            cfg["responseSchema"] = schema
        if self.thinking_budget is not None:
            cfg["thinkingConfig"] = {"thinkingBudget": self.thinking_budget}
        body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                           "generationConfig": cfg}).encode("utf-8")
        req = urllib.request.Request(API.format(model=self.model), data=body, method="POST",
                                     headers={"Content-Type": "application/json",
                                              "x-goog-api-key": self.key})
        for attempt in range(retries + 1):
            try:
                with urllib.request.urlopen(req, context=self.ctx, timeout=180) as resp:
                    out = json.load(resp)
                break
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:300]
                if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                    time.sleep(2 ** attempt * 3)
                    continue
                raise RuntimeError(f"Gemini {exc.code}: {detail}") from exc
            except (urllib.error.URLError, TimeoutError):
                if attempt < retries:
                    time.sleep(2 ** attempt * 3)
                    continue
                raise
        meta = out.get("usageMetadata") or {}
        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += meta.get("promptTokenCount", 0)
        self.usage["output_tokens"] += meta.get("candidatesTokenCount", 0)
        self.usage["thinking_tokens"] += meta.get("thoughtsTokenCount", 0)
        parts = ((out.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()

    def generate_json(self, prompt: str, schema: dict, **kw) -> dict:
        text = self.generate(prompt, schema=schema, **kw)
        text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return json.loads(text)

    def cost_usd(self) -> float:
        p_in, p_out = PRICES.get(self.model, (0.0, 0.0))
        u = self.usage
        return round((u["prompt_tokens"] * p_in + (u["output_tokens"] + u["thinking_tokens"]) * p_out) / 1e6, 4)

    def usage_report(self) -> dict:
        return {"model": self.model, **self.usage, "est_cost_usd": self.cost_usd()}
