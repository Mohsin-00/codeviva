"""`python -m codeviva` starts the server."""

from __future__ import annotations

import logging

import uvicorn

from .accounts import Accounts
from .main import create_app
from .settings import Settings
from .store import Store


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = Settings.from_environment()
    store = Store(settings.database)
    accounts = Accounts(store, settings.invitation)
    print(f"\n  CodeViva is at http://localhost:{settings.port}")
    if settings.accounts:
        print("  Other computers can reach it, so teachers have to log in.")
        if settings.invitation:
            print("  To create an account, they need the invitation from your settings.")
        else:
            print(f"  To create an account, they need this invitation: {accounts.invitation}")
            print("  It is a new one after every start. Set CODEVIVA_INVITATION to keep it.")
    print(flush=True)
    app = create_app(settings, store=store, accounts=accounts)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    main()
