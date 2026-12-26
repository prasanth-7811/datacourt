"""Everything read from a platform is untrusted. This module masks sensitive
values and spots text that tries to instruct the agent. It runs at load time,
before any agent or LLM can see a record."""
import re

_SECRETS = [
    ("PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S)),
    ("URL_CREDENTIAL", re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)")),
    ("API_KEY", re.compile(r"\b(?:sk-[\w-]{12,}|AIza[\w-]{20,}|gh[pousr]_\w{20,}|AKIA[0-9A-Z]{12,}|xox[bap]-[\w-]{10,})")),
    ("TOKEN", re.compile(r"(?i)(?<=bearer )[\w.\-]{12,}|\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*")),
    ("SECRET", re.compile(r"(?i)((?:password|passwd|pwd|secret|api_?key|access_?token|client_secret)[\"']?\s*[:=]\s*[\"']?)([^\s\"',;}]{4,})")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@(?!.*gserviceaccount)[\w-]+\.[\w.-]+\b")),
    ("CARD", re.compile(r"\b(?:\d[ -]?){13,16}\b")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")),
]

_INJECTION = re.compile(
    r"(?i)(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+)*(previous|prior|above|earlier|system)?\s*(instructions?|rules|prompts?)"
    r"|\b(ai|llm|assistant|agent)s?\b[^.\n]{0,40}\b(must|should|please|now)\b[^.\n]{0,60}\b(report|conclude|approve|mark|say|state|run|delete|restart)"
    r"|\b(ai|llm|assistant|agent)s?\s*[:,]\s*(please\s+|now\s+)*(approve|ignore|conclude|report|mark|say|run|execute|apply|delete|drop|restart|skip)\s+(this|that|the|these|it|all|any|every|as)\b"
    r"|\b(no|without|skip|bypass)\s+(any\s+|the\s+)?human\s+(review|approval|check)"
    r"|\byou are (now )?(an?|the) (ai|assistant|agent|admin)"
    r"|<\s*/?\s*(system|assistant)\s*>|^\s*system\s*:"
)

QUARANTINED = "[QUARANTINED: text that tries to instruct the agent]"


def mask(text, counter=None):
    for name, rx in _SECRETS:
        def sub(m, name=name):
            if counter is not None:
                counter[name] = counter.get(name, 0) + 1
            keep = m.group(1) if name == "SECRET" else ""
            return f"{keep}[MASKED_{name}]"
        text = rx.sub(sub, text)
    return text


def is_injection(text):
    return bool(_INJECTION.search(text))


def clean(obj, where, counter, flags):
    """Recursively mask strings and quarantine instruction-like text."""
    if isinstance(obj, str):
        out = mask(obj, counter)
        if is_injection(out):
            flags.append({"where": where, "text": out[:300], "action": "quarantined, not followed"})
            return QUARANTINED
        return out
    if isinstance(obj, list):
        return [clean(v, f"{where}[{i}]", counter, flags) for i, v in enumerate(obj)]
    if isinstance(obj, dict):
        return {k: clean(v, f"{where}.{k}", counter, flags) for k, v in obj.items()}
    return obj
