"""`python -m codeviva.password sara@uni.example` gives a teacher a new password, if the old one is forgotten.

It works on the computer where the server runs, also while it is running.
"""

from __future__ import annotations

import sys

from .accounts import Accounts
from .errors import Problem
from .settings import Settings
from .store import Store


def main(arguments: list[str]) -> str:
    if len(arguments) != 1:
        raise SystemExit(__doc__)
    accounts = Accounts(Store(Settings.from_environment().database))
    try:
        return accounts.new_password(arguments[0])
    except Problem as problem:
        raise SystemExit(str(problem)) from None


if __name__ == "__main__":
    print(f"The new password is {main(sys.argv[1:])}")
