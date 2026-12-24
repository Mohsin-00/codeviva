"""Teacher accounts, for a server that several people can reach.

On a teacher's own computer nobody has to log in, because the server does not answer anyone else.
As soon as it listens on the network, there is no way around an account. To get one, a teacher
needs the invitation, which only the person who runs the server knows.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any

from .errors import Problem
from .store import Store

DAYS = 14  # until a teacher has to log in again
SHORTEST_PASSWORD = 10

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
# Hard to compute on purpose: a fifth of a second and 32 MB for each guess.
_COST, _BLOCK, _TIMES = 2**15, 8, 3


class Refused(Problem):
    """Not logged in, or not let in."""


class TooOften(Problem):
    """Too many wrong passwords."""


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=_COST, r=_BLOCK, p=_TIMES, maxmem=2**27, dklen=32)
    return f"scrypt${_COST}${_BLOCK}${_TIMES}${salt.hex()}${key.hex()}"


def password_fits(password: str, stored: str) -> bool:
    _, cost, block, times, salt, key = stored.split("$")
    guess = hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=int(cost),
        r=int(block),
        p=int(times),
        maxmem=2**27,
        dklen=32,
    )
    return hmac.compare_digest(guess.hex(), key)


class Accounts:
    def __init__(self, store: Store, invitation: str = "") -> None:
        self._store = store
        self.invitation = invitation or secrets.token_hex(4)
        self._wrong = _Attempts(most=8, seconds=15 * 60)
        self._nobody = hash_password(secrets.token_hex(8))

    def sign_up(self, name: str, email: str, password: str, invitation: str, address: str) -> str:
        self._wrong.check(address)
        if not hmac.compare_digest(invitation.strip().encode(), self.invitation.encode()):
            self._wrong.add(address)
            raise Refused("This invitation is not right. The person who runs the server has it.")
        if not _EMAIL.fullmatch(email.strip()):
            raise Problem("Please check the email address.")
        if len(password) < SHORTEST_PASSWORD:
            raise Problem(f"The password needs at least {SHORTEST_PASSWORD} characters.")
        teacher = self._store.add_teacher(name.strip(), email.strip().lower(), hash_password(password))
        if teacher is None:
            raise Problem("There is already an account with this email address.")
        return self._begin(teacher)

    def log_in(self, email: str, password: str, address: str) -> str:
        email = email.strip().lower()
        self._wrong.check(email)
        self._wrong.check(address)
        teacher = self._store.teacher_by_email(email)
        # The same work for an address that does not exist, so that the time gives nothing away.
        fits = password_fits(password, teacher["password"] if teacher else self._nobody)
        if teacher is None or not fits:
            self._wrong.add(email)
            self._wrong.add(address)
            raise Refused("The email address or the password is wrong.")
        return self._begin(teacher["id"])

    def new_password(self, email: str) -> str:
        """For a teacher who has forgotten the old one."""
        password = secrets.token_urlsafe(9)
        if not self._store.set_password(email.strip().lower(), hash_password(password)):
            raise Problem(f"There is no account with the address {email}.")
        return password

    def _begin(self, teacher: int) -> str:
        token = secrets.token_urlsafe(32)
        ends_at = datetime.now(timezone.utc) + timedelta(days=DAYS)
        self._store.add_session(_hash(token), teacher, ends_at.isoformat(timespec="seconds"))
        return token

    def teacher(self, token: str) -> dict[str, Any] | None:
        return self._store.teacher_of_session(_hash(token)) if token else None

    def log_out(self, token: str) -> None:
        self._store.end_session(_hash(token))


def _hash(token: str) -> str:
    """Whoever gets hold of the database cannot log in with what is in it."""
    return hashlib.sha256(token.encode()).hexdigest()


class _Attempts:
    """Counts wrong passwords, and makes somebody wait who has had too many."""

    def __init__(self, most: int, seconds: float) -> None:
        self._most = most
        self._seconds = seconds
        self._times: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def add(self, who: str) -> None:
        with self._lock:
            self._times[who].append(time.monotonic())

    def check(self, who: str) -> None:
        with self._lock:
            times = self._times.get(who)
            while times and times[0] < time.monotonic() - self._seconds:
                times.popleft()
            if times is not None and not times:
                del self._times[who]
            if times and len(times) >= self._most:
                raise TooOften("Too many wrong tries. Please wait a quarter of an hour.")
