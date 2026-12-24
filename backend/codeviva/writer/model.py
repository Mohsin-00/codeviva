"""Getting the language model that the settings ask for."""

from __future__ import annotations

import os
from threading import Lock

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

from ..errors import Problem

# The providers that can be used, and where the key of each one is looked for.
_KEYS: dict[str, tuple[str, ...]] = {
    "google_genai": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    "openai": ("OPENAI_API_KEY",),
    "groq": ("GROQ_API_KEY",),
    "ollama": (),  # runs on this computer and needs none
}


class Model:
    """The language model, which is only made when it is needed for the first time.

    One is shared by everything that asks it, so that a whole class together stays below the
    number of calls that a free plan allows in a minute.
    """

    def __init__(self, name: str = "", calls_per_minute: int = 0, chat: BaseChatModel | None = None) -> None:
        self.name = name  # `provider:model`. Empty: there is none.
        self._calls_per_minute = calls_per_minute
        self._chat = chat
        self._lock = Lock()

    def __bool__(self) -> bool:
        return bool(self.name)

    def get(self) -> BaseChatModel:
        """The model, or a `Problem` that says what is missing."""
        with self._lock:
            if self._chat is None:
                self._chat = make_model(self.name, self._calls_per_minute)
            return self._chat


def make_model(name: str, calls_per_minute: int = 0) -> BaseChatModel:
    """`google_genai:gemini-3.8-flash` -> a model that is ready to be asked."""
    provider, _, model = name.partition(":")
    if not model:
        raise Problem(f"CODEVIVA_MODEL has to be written as provider:model, not “{name}”.")
    if provider not in _KEYS:
        raise Problem(f"CODEVIVA_MODEL cannot use “{provider}”. It can use {', '.join(_KEYS)}.")
    keys = _KEYS[provider]
    if keys and not any(os.environ.get(key) for key in keys):
        raise Problem(f"To use {name}, put {keys[0]} into the file .env.")
    options: dict[str, object] = {}
    if provider != "ollama":
        options["max_retries"] = 4  # waits and tries again when it is asked to slow down
    if calls_per_minute > 0:
        options["rate_limiter"] = InMemoryRateLimiter(
            requests_per_second=calls_per_minute / 60, max_bucket_size=max(1, calls_per_minute // 6)
        )
    try:
        return init_chat_model(model, model_provider=provider, **options)
    except ImportError:
        package = f"langchain-{provider.replace('_', '-')}"
        raise Problem(f"To use {name}, install its package first: pip install {package}") from None
    except Exception as error:
        raise Problem(f"{name} could not be started: {str(error).splitlines()[0][:200]}") from error
