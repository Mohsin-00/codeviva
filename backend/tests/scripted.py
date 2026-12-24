"""A language model that says what the test wants it to say."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

Reply = Callable[[str], Any]


class ScriptedModel(BaseChatModel):
    """Answers through the same tool call that a real model would make.

    `reply` gets the prompt, and gives a list of questions or what was heard in an answer.
    """

    reply: Reply
    prompts: list[str] = []
    tool: str = ""

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> ScriptedModel:
        bound = ScriptedModel(reply=self.reply, tool=tools[0].__name__)
        bound.prompts = self.prompts  # the same list, for the test to look at
        return bound

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        prompt = str(messages[-1].content)
        self.prompts.append(prompt)
        reply = self.reply(prompt)
        call = {
            "name": self.tool,
            "args": {"questions": reply} if isinstance(reply, list) else reply,
            "id": "1",
        }
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content="", tool_calls=[call]))])


def targets(prompt: str) -> dict[int, str]:
    """The targets in a prompt: number -> everything that is said about it."""
    parts = re.findall(r'<target number="(\d+)".*?>(.*?)</target>', prompt, re.DOTALL)
    return {int(number): text for number, text in parts}


def question(target: int, **changes: Any) -> dict[str, Any]:
    return {
        "target": target,
        "question": "What happens on line 2?",
        "good_answer": ["It stops."],
        "follow_up": "Why?",
        "weak_answer": "Does not know.",
        **changes,
    }
