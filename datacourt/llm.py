"""Provider-neutral LLM client over plain HTTP. No SDK needed.
Set LLM_PROVIDER, LLM_MODEL and LLM_API_KEY. Without them DataCourt runs offline."""
import json
import os
import re
import time

import requests

BASES = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "anthropic": "https://api.anthropic.com/v1",
}


class LLMError(Exception):
    pass


def asked_wait(r):
    """Seconds the provider asks us to wait, or None."""
    m = re.search(r'"retryDelay":\s*"([\d.]+)s"', r.text) or re.search(r"^([\d.]+)$", r.headers.get("retry-after", ""))
    return float(m.group(1)) if m else None


class LLM:
    patience = 10  # longest single wait in seconds; scoring scripts raise it

    def __init__(self, provider, model, key, base=None):
        if not base and provider not in BASES:
            raise LLMError(f"LLM_PROVIDER must be one of {', '.join(BASES)}")
        self.provider, self.model, self.key = provider, model, key
        self.base = (base or BASES[provider]).rstrip("/")
        self.calls = self.tokens_in = self.tokens_out = 0
        self.send_temperature = True

    @classmethod
    def from_env(cls):
        p, m, k = (os.getenv(x, "").strip() for x in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY"))
        if not any((p, m, k)):
            return None
        if not all((p, m, k)):
            raise LLMError("Set all of LLM_PROVIDER, LLM_MODEL and LLM_API_KEY, or none of them")
        return cls(p.lower(), m, k, os.getenv("LLM_BASE_URL") or None)

    def _post(self, system, messages):
        if self.provider == "anthropic":
            url = f"{self.base}/messages"
            head = {"x-api-key": self.key, "anthropic-version": "2023-06-01"}
            body = {"model": self.model, "max_tokens": 4000, "system": system, "messages": messages}
        else:
            url = f"{self.base}/chat/completions"
            head = {"Authorization": f"Bearer {self.key}"}
            body = {"model": self.model, "messages": [{"role": "system", "content": system}, *messages]}
        if self.send_temperature:
            body["temperature"] = 0
        for attempt in range(4):
            try:
                r = requests.post(url, headers=head, json=body, timeout=90)
            except requests.RequestException as e:
                raise LLMError(f"cannot reach {self.provider}: {type(e).__name__}") from None
            if r.status_code == 400 and "temperature" in r.text and "temperature" in body:
                self.send_temperature = False
                del body["temperature"]
                continue
            if r.status_code in (429, 500, 502, 503, 529) and attempt < 3:
                wait = asked_wait(r) if r.status_code == 429 else None
                wait = 2 ** (attempt + 1) if wait is None else wait + 1
                if wait > self.patience:
                    raise LLMError(f"{self.provider} rate limit: asked to wait {wait:.0f} s")
                time.sleep(wait)
                continue
            if r.status_code != 200:
                raise LLMError(f"{self.provider} returned HTTP {r.status_code}: {r.text[:200]}")
            return r.json()
        raise LLMError(f"{self.provider} kept failing")

    def json(self, system, messages):
        """Return (parsed object, raw text)."""
        d = self._post(system, messages)
        self.calls += 1
        u = d.get("usage") or {}
        self.tokens_in += u.get("prompt_tokens", u.get("input_tokens", 0)) or 0
        self.tokens_out += u.get("completion_tokens", u.get("output_tokens", 0)) or 0
        try:
            if self.provider == "anthropic":
                text = "".join(b.get("text", "") for b in d["content"])
            else:
                text = d["choices"][0]["message"].get("content") or ""  # some replies carry no text
        except (KeyError, IndexError, TypeError, AttributeError):
            raise LLMError("unexpected response shape") from None
        m = re.search(r"\{.*\}", text, re.S)
        try:
            return json.loads(m.group(0)), text
        except (AttributeError, json.JSONDecodeError):
            return None, text or "(empty)"
