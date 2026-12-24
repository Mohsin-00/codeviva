"""Logins: tokens, passwords, and who is allowed to do what."""

from __future__ import annotations

import re
from collections.abc import Iterator

from tree_sitter import Node

from ..code.model import Call, Unit, line, parents, squeeze, text
from ..code.secrets import MASK
from ..code.syntax import arguments
from ..project import Project
from .base import (
    CORE,
    TRACE,
    WARM_UP,
    WHAT_IF,
    WHY,
    Draft,
    Finding,
    at,
    called,
    listing,
    probe,
    spot,
)
from .errors import fate

_PASSWORD = re.compile(r"passw(or)?d|passwd|\bpwd\b|passcode", re.IGNORECASE)
SIGN = re.compile(
    r"^(jwt|jsonwebtoken|jose|JWT)\.(sign|encode)$|(^|\.)(create_access_token|WriteToken|JwtSecurityToken|createToken|generateToken|SignJWT)$"
)
VERIFY = re.compile(
    r"^(jwt|jsonwebtoken|jose|JWT)\.(verify|decode)$|(^|\.)(ValidateToken|jwtVerify|verifyIdToken)$"
)
HASH = re.compile(
    r"(^|\.)(generate_password_hash|hashpw|hashSync|HashPassword|password_hash|make_password|gensalt)$"
    r"|(^|\b)(bcrypt|bcryptjs|argon2|pwd_context|ph|passwordEncoder|encoder)\.(hash|encode|HashPassword)$|(^|\.)Hash\.make$"
)
CHECK = re.compile(
    r"(^|\.)(check_password_hash|checkpw|compareSync|VerifyHashedPassword|password_verify|check_password)$"
    r"|(^|\b)(bcrypt|bcryptjs|argon2|pwd_context|ph|passwordEncoder|encoder)\.(compare|verify|matches|Verify)$|(^|\.)Hash\.check$"
)
_FAST_HASH = re.compile(
    r"(^|\.)(md5|sha1|sha224|sha256|sha512|createHash|MD5|SHA1|SHA256)(\.(Create|HashData))?$"
)


@probe("token_made", "Making the login token", WHAT_IF, CORE, 10)
def token_made(unit: Unit, project: Project) -> Iterator[Finding]:
    for call in unit.calls:
        if not SIGN.search(call.full) or unit.file.is_test:
            continue
        if project.graph.resolve(call.name, unit) is not None:
            continue  # their own helper: the question belongs inside it
        inside = f"What the code puts in: {_put_in_token(call, unit)}."
        expires = re.search(
            r"expires?_?in|\bexp\b|expires|expiration|setExpiration", unit.source, re.IGNORECASE
        )
        yield Finding(
            unit,
            at(call.node),
            Draft(
                f"{spot(unit, call.node)} makes the token that the user gets after logging in. What is in it? "
                "Can the user read that, and what stops them from changing it?",
                (
                    inside,
                    "Anyone who has the token can read it. It is encoded, not encrypted.",
                    "A change breaks the signature, and only the server has the key to make a new one.",
                    "It has an expiry date, so a stolen token stops working at some point."
                    if expires
                    else "No expiry date is set in this function. A stolen token would go on working.",
                ),
                "Somebody copies another user's token out of the browser. What can they do with it?",
                "Says that the token is encrypted, or that nobody can see it.",
            ),
        )
        return


def _put_in_token(call: Call, unit: Unit) -> str:
    if unit.lang.key == "csharp":  # `new Claim("id", …)`, somewhere above
        claims = [
            text(arguments(c.node)[0]).strip('"')
            for c in unit.calls
            if c.name == "Claim" and arguments(c.node)
        ]
        return listing(claims[:4]) if claims else "the claims that are listed above"
    given = arguments(call.node)
    return f"`{squeeze(text(given[0]), 60)}`" if given else "what stands in the brackets"


@probe("token_checked", "Checking the login token", WHAT_IF, CORE, 10)
def token_checked(unit: Unit, project: Project) -> Iterator[Finding]:
    for call in unit.calls:
        if (
            not VERIFY.search(call.full)
            or unit.file.is_test
            or not call.receiver
            and project.graph.resolve(call.name, unit)
        ):
            continue
        if unit.lang.family == "javascript" and call.name == "decode":
            yield Finding(
                unit,
                at(call.node),
                Draft(
                    f"{spot(unit, call.node)} uses `{call.shown}`, not `verify`. What is the difference, and what "
                    "could somebody do with that?",
                    (
                        "`decode` only reads the token. It does not check the signature.",
                        "So anyone can write a token with another user's id in it, and this line accepts it.",
                    ),
                    "Where in the project is the signature checked, if not here?",
                    "Says that both do the same.",
                ),
                boost=1.2,
            )
            return
        handler = next((p for p in parents(call.node, unit.node) if p.type == "try_statement"), None)
        catch = next(
            (n for n in unit.of(unit.lang.catches) if handler is not None and n.parent == handler), None
        )
        has_callback = any(node.type in unit.lang.functions for node in arguments(call.node))
        if catch is not None:
            does = fate(catch, unit)
            then = f"The error is caught on line {line(catch)}" + (f", which {does}." if does else ".")
        elif has_callback:
            then = "The error is handed to the function in the last argument, which has to look at it."
        else:
            then = f"Nothing in {called(unit)} catches it, so whoever called it has to."
        yield Finding(
            unit,
            at(call.node, *([catch] if catch is not None else [])),
            Draft(
                f"What happens on line {call.line} in {called(unit)} when the token has expired? And when "
                "somebody has changed one letter in it?",
                (
                    f"In both cases `{call.shown}` refuses the token with an error.",
                    then,
                    "Says what the user gets to see in the end, such as a 401 or the login page.",
                ),
                "How does this line notice a change, without a copy of the token in the database?",
                "Says that it checks whether the token is in the database.",
            ),
        )
        return


@probe("password_hashed", "Storing passwords", WHY, CORE, 9)
def password_hashed(unit: Unit, project: Project) -> Iterator[Finding]:
    for call in unit.calls:
        if unit.file.is_test:
            return
        given = arguments(call.node)
        about = " ".join(text(node) for node in given)
        if _FAST_HASH.search(call.full) and _PASSWORD.search(
            about + call.receiver + unit.source_line(call.line)
        ):
            name = re.sub(r"^.*?(md5|sha\d+).*$", r"\1", (call.full + about).lower(), flags=re.DOTALL)
            yield Finding(
                unit,
                at(call.node),
                Draft(
                    f"{spot(unit, call.node)} turns the password into a hash with {name.upper()}. Somebody gets hold "
                    "of the database. How hard is it for them to find the passwords?",
                    (
                        f"Easy. {name.upper()} is made to be fast, so they can try billions of guesses.",
                        "Without a salt, two people with the same password have the same hash.",
                        "bcrypt, scrypt and Argon2 are made for passwords: slow on purpose, and salted.",
                    ),
                    "Why is it good that bcrypt is slow?",
                    "Says that a hash cannot be reversed, and that this makes it safe.",
                ),
                boost=1.15,
            )
            return
        if not HASH.search(call.full) or call.name == "gensalt":
            continue
        rounds = next((text(node) for node in given[1:] if node.type in unit.lang.numbers), "")
        yield Finding(
            unit,
            at(call.node),
            Draft(
                f"{spot(unit, call.node)} hashes the password before it is saved. Why not encrypt it instead? Then "
                "you could tell people their password when they forget it.",
                (
                    "A hash cannot be turned back, so a stolen database does not give the passwords away.",
                    "Encryption can be undone by anyone who gets the key, and the server has to have it.",
                    "For a forgotten password you set a new one. You never show the old one.",
                    *(
                        [
                            f"The {rounds} says how slow the hash is made on purpose. Each step up doubles the work."
                        ]
                        if rounds
                        else []
                    ),
                ),
                f"What does the {rounds} do?"
                if rounds
                else "Two users pick the same password. Are their hashes the same?",
                "Uses “hashing” and “encryption” as if they were the same thing.",
            ),
        )
        return


@probe("password_checked", "Checking a password", TRACE, CORE, 9)
def password_checked(unit: Unit, project: Project) -> Iterator[Finding]:
    if unit.file.is_test:
        return
    for call in unit.calls:
        if CHECK.search(call.full):
            yield Finding(
                unit,
                at(call.node),
                Draft(
                    f"The database only has the hash of the password. So how does line {call.line} in "
                    f"{called(unit)} know that the user typed the right one?",
                    (
                        "It hashes what was typed, with the salt that is stored inside the old hash, and compares.",
                        "Nothing is decrypted.",
                        "Hashing it again and comparing with `==` would fail, because each new hash gets a new salt.",
                    ),
                    "Why does the login not say whether the email or the password was wrong?",
                    "Says that it decrypts the saved password.",
                ),
            )
            return
    for node in unit.of(("comparison_operator", "binary_expression", "method_invocation")):
        sides = _compared(node)
        if sides is None or MASK in "".join(sides):
            continue
        left, right = sides
        if not (_PASSWORD.search(left) and _PASSWORD.search(right)) or re.search(
            r"confirm|repeat|again|2|new|old|hash|retype|re_?pass", left + right, re.IGNORECASE
        ):
            continue
        if not re.search(r"[.\[>]", left + right):
            continue  # neither side comes out of a stored record
        yield Finding(
            unit,
            at(node),
            Draft(
                f"{spot(unit, node)} compares the passwords directly: `{squeeze(text(node), 60)}`. What does that "
                "tell me about how passwords are kept in your database?",
                (
                    "They are kept as plain text.",
                    "Anyone who gets to see the database can read all of them, and try them on other sites.",
                    "They should be saved as a salted hash, with bcrypt for example, and checked with its own "
                    "compare function.",
                ),
                "What would you have to change, and what happens to the users who are already registered?",
                "Says that it is safe because the database has a password.",
            ),
            boost=1.2,
        )
        return


def _compared(node: Node) -> tuple[str, str] | None:
    if node.type == "method_invocation":  # Java: `a.equals(b)`
        given = arguments(node)
        if text(node.child_by_field_name("name")) == "equals" and len(given) == 1:
            return text(node.child_by_field_name("object")), text(given[0])
        return None
    parts = [child for child in node.children if "comment" not in child.type]
    if len(parts) == 3 and text(parts[1]) in ("==", "===", "!=", "!=="):
        return text(parts[0]), text(parts[2])
    return None


_GUARD = re.compile(
    r"login_required|jwt_required|token_required|auth_required|permission_required|admin_required|requires_auth|"
    r"\bAuthorize\b|PreAuthorize|Secured|RolesAllowed|UseGuards"
)
_GUARD_ARGUMENT = re.compile(r"Depends\(\s*(\w*(?:user|auth|admin|token)\w*)", re.IGNORECASE)
_GUARD_NAME = re.compile(r"auth|protect|verify|admin|logged|guard|require|jwt", re.IGNORECASE)


@probe("guarded", "What keeps strangers out", WHAT_IF, WARM_UP, 8)
def guarded(unit: Unit, project: Project) -> Iterator[Finding]:
    """A route that only some people may use, and the line that makes sure of it."""
    route = project.route_of.get(unit)
    guard = next((d for d in unit.decorators if _GUARD.search(d)), "")
    if not guard and route is not None:
        guard = next((g for g in route.guards if _GUARD_NAME.search(g)), "")
        if not guard and (match := _GUARD_ARGUMENT.search(unit.source.split("):")[0])):
            guard = match.group(1)
    if not guard or re.search(r"log_?out|sign_?out", unit.name, re.IGNORECASE):
        return
    what = f"`{route.label.strip()}`" if route is not None else called(unit)
    yield Finding(
        unit,
        ((unit.start, unit.start + min(3, unit.length - 1)),),
        Draft(
            f"You take `{guard if len(guard) <= 40 else guard.split('(')[0]}` away from {what}. What can somebody do then that they could not do "
            "before? The button in the app is hidden for them anyway.",
            (
                "Anyone who knows the address can send the request, without logging in or without the right role.",
                "A hidden button does not help. Requests can be sent without the page, with curl or Postman.",
            ),
            "How does that line know who is asking?",
            "Says that nothing would happen, because the page checks it already.",
        ),
    )
