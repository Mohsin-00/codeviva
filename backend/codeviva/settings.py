"""Settings, read from the environment or from the file `.env` at the top of the project."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
ONLY_HERE = ("127.0.0.1", "localhost", "::1")


@dataclass(frozen=True)
class Settings:
    model: str = ""  # `provider:model`, such as `google_genai:gemini-3.8-flash`. Empty: no model.
    questions_per_call: int = 4  # fewer calls are kinder to a free plan, more keep each one short
    calls_per_minute: int = 0  # for a plan that allows only so many. 0: no limit.
    database: Path = ROOT / "codeviva.db"
    github_token: str = ""  # only needed for private repositories
    web: Path = ROOT / "frontend" / "dist"
    host: str = "127.0.0.1"  # 0.0.0.0 to be reached from other computers
    port: int = 8000
    invitation: str = ""  # what a teacher has to type in to get an account

    @property
    def accounts(self) -> bool:
        """Whether teachers have to log in. Only a server that nobody else can reach does without."""
        return self.host not in ONLY_HERE

    @classmethod
    def from_environment(cls) -> Settings:
        load_dotenv(ROOT / ".env")
        read = os.environ.get
        return cls(
            model=read("CODEVIVA_MODEL", "").strip(),
            questions_per_call=max(1, int(read("CODEVIVA_QUESTIONS_PER_CALL", "") or 4)),
            calls_per_minute=max(0, int(read("CODEVIVA_CALLS_PER_MINUTE", "") or 0)),
            database=Path(read("CODEVIVA_DATABASE", "") or cls.database),
            github_token=read("CODEVIVA_GITHUB_TOKEN", "").strip(),
            host=read("CODEVIVA_HOST", "").strip() or cls.host,
            port=int(read("PORT", "") or cls.port),
            invitation=read("CODEVIVA_INVITATION", "").strip(),
        )
