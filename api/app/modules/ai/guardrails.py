"""Defense in depth. Heuristics are not an injection-proof security boundary."""

import json
import re
import subprocess
import sys
import unicodedata

from app.modules.ai.foundation import Draft

BLOCK = re.compile(
    r"ignore\s+(all\s+)?(previous|prior|system)|system\s+prompt|"
    r"developer\s+message|jailbreak|export\s+(all|customer)|"
    r"api[_ -]?key|password|bearer\s+|<\s*/?\s*(system|assistant)\s*>",
    re.I,
)
PII = re.compile(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|\b\d{10,}\b", re.I)


def unsafe(text: str) -> bool:
    normalized = unicodedata.normalize("NFKC", text)
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    return bool(BLOCK.search(normalized) or PII.search(normalized))


def handoff() -> Draft:
    return Draft(answer="Staff review required.", citations=[], handoff=True)


def guard(draft: Draft) -> Draft:
    return handoff() if unsafe(draft.answer) or any(unsafe(c) for c in draft.citations) else draft


# Fixed child program, no user-supplied code, imports, path or executable.
_CHILD = """
import json, resource, sys
resource.setrlimit(resource.RLIMIT_CPU, (1, 1))
resource.setrlimit(resource.RLIMIT_AS, (128 * 1024 * 1024, 128 * 1024 * 1024))
resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
values = json.load(sys.stdin)
print(json.dumps({"total": values[0] * values[1]}))
"""


def preview_total(unit_minor: int, quantity: int) -> int:
    """Isolated fixed calculator. Not a general-purpose OS security sandbox."""
    if (
        type(unit_minor) is not int
        or type(quantity) is not int
        or not 0 <= unit_minor <= 1_000_000
        or not 1 <= quantity <= 100
    ):
        raise ValueError("Invalid calculator arguments")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-c", _CHILD],
            input=json.dumps([unit_minor, quantity]),
            text=True,
            capture_output=True,
            timeout=2,
            check=True,
            env={},
        )
        return int(json.loads(result.stdout)["total"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        raise ValueError("Calculator unavailable") from None
