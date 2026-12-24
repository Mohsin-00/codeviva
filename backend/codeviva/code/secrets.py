"""Taking passwords and keys out of the code before anything else sees it.

Student repositories often hold real keys. They are masked while the files are read,
so they never reach the database, the screen or a language model. What is left is the
mask, and that is how the question about hard-coded secrets finds its place.
"""

from __future__ import annotations

import re

MASK = "••••••"

# Values that are secrets whatever they are called.
_KNOWN = re.compile(
    r"""sk-[A-Za-z0-9_-]{16,}            # OpenAI and others
      | AIza[0-9A-Za-z_-]{30,}           # Google
      | gh[pousr]_[A-Za-z0-9]{30,} | github_pat_\w{40,}
      | gsk_[A-Za-z0-9]{20,}             # Groq
      | AKIA[0-9A-Z]{16}                 # AWS
      | xox[baprs]-[\w-]{10,}            # Slack
      | [sr]k_(?:live|test)_[0-9A-Za-z]{16,}  # Stripe
      | eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}  # a finished JWT
    """,
    re.VERBOSE,
)
_LOGIN_IN_URL = re.compile(r"""(\b[a-z][a-z0-9+.-]*://[^\s:/@'"`]+:)([^\s@'"`$<{]{3,})(@)""")

_STRONG = r"[\w-]*(?:secret|api[_-]?key|access[_-]?key|private[_-]?key|passw(?:or)?d|passwd|pwd)[\w-]*"
_WEAK = r"[\w-]*token[\w-]*"
_VALUE = r"""(["'`])([^"'`\s]{6,})\3"""
_ASSIGNED = r"""(["']?\]?\s*(?::\s*[\w.\[\]]+\s*)?(?:={1,3}|:|=>)\s*)"""
_NAMED = re.compile(rf"\b({_STRONG}|{_WEAK}){_ASSIGNED}{_VALUE}", re.IGNORECASE)
_DEFAULT = re.compile(
    rf"""(?:getenv|environ\.get|env|config)\(\s*["']({_STRONG})["'](\s*,\s*){_VALUE}""", re.IGNORECASE
)
_FALLBACK = re.compile(rf"\b({_STRONG})(\s*(?:\|\||\?\?|\bor\b)\s*){_VALUE}", re.IGNORECASE)
# `jwt.sign(user, "secret")`, and `secret: "keyboard cat"` with its space.
_SIGNED_WITH = re.compile(
    r"""(\bjwt\.(?:sign|verify|encode|decode)\((?:[^"'`()]|\([^()]*\)|\{[^{}]*\})*?,\s*)(["'`])(?![HREP]S\d{3}\2)([^"'`]{4,})\2"""
)
_PHRASE = re.compile(r"""(\b\w*secret(?:_?key)?["']?\s*[:=]\s*)(["'`])([^"'`\n]{6,60})\2""", re.IGNORECASE)

# `passwordError = "Required"` and `type: "password"` are not secrets.
_NOT_A_SECRET_NAME = re.compile(
    r"(type|url|uri|field|name|label|placeholder|error|message|msg|text|title|endpoint|path|route|"
    r"regex|pattern|header|input|id|hash|scheme|column|key_func|status|policy|confirm|confirmation)s?$",
    re.IGNORECASE,
)
_NOT_A_SECRET_VALUE = re.compile(
    r"^(password\w*|passwd|username|secret|bearer|access|refresh|token\w*|required|invalid|"
    r"string|hidden|basic|null|none|undefined|process\.env\S*|[/.#@]\S*|\S*[{<(]\S*|https?:\S*|\w+\.\w+\(?\S*)$",
    re.IGNORECASE,
)


def _mask_named(match: re.Match[str]) -> str:
    whole, name, value = match.group(0), match.group(1), match.group(4)
    if _NOT_A_SECRET_NAME.search(name) or _NOT_A_SECRET_VALUE.match(value):
        return whole
    is_weak = not re.fullmatch(_STRONG, name, re.IGNORECASE)
    if is_weak and not (len(value) >= 12 and re.search(r"\d", value)):
        return whole  # `token == "NEWLINE"` in a parser
    return whole[: match.start(4) - match.start(0)] + MASK + whole[match.end(4) - match.start(0) :]


def mask_secrets(source: str) -> str:
    """The same code, line for line, with the secrets replaced."""
    source = _KNOWN.sub(MASK, source)
    source = _LOGIN_IN_URL.sub(rf"\1{MASK}\3", source)
    for pattern in (_NAMED, _DEFAULT, _FALLBACK):
        source = pattern.sub(_mask_named, source)
    source = _SIGNED_WITH.sub(rf"\1\2{MASK}\2", source)
    return _PHRASE.sub(
        lambda m: (
            m.group(0)
            if _NOT_A_SECRET_VALUE.match(m.group(3))
            else f"{m.group(1)}{m.group(2)}{MASK}{m.group(2)}"
        ),
        source,
    )
