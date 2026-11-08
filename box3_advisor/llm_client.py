"""
Wraps the Anthropic API call that every Level 3 step uses to turn gathered
evidence into a structured, schema-validated result.

Uses a single strict tool whose input schema is the pydantic model's JSON schema,
so output is never parsed out of free text.

The tool is forced where the model allows it. In live runs on Haiku, leaving the
choice on "auto" often produced raw markup inside a field, with the real fields
left nearly empty (4 of 6 first answers, against 0 of 6 when forced). Some models
(e.g. Sonnet 5.5 and Opus 5.5) reject a forced tool with a 400, so those fall back
to "auto" plus an explicit instruction. A reply that skips the tool is handled the
same way as an invalid one.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Callable, TypeVar

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel

ModelT = TypeVar("ModelT", bound=BaseModel)

DEFAULT_MODEL = "claude-haiku-5-5"
MAX_TOKENS = 16000
TOOL_NAME = "submit_result"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

_TOOL_INSTRUCTION = (
    f"\n\nSubmit your answer by calling the {TOOL_NAME} tool exactly once. "
    "Don't answer in plain text. Each field holds only its own plain-text value, with no "
    "XML tags. Put a list's items in that list, never inside another field."
)


_TOOL_MARKUP = re.compile(r"</[A-Za-z_]+>|<parameter\b|<invoke\b")
_PLACEHOLDERS = {"placeholder", "todo", "tbd", "n/a placeholder"}


class LLMError(RuntimeError):
    """The call failed in a way the caller should show to the user."""


def load_environment() -> None:
    """Load the project's .env. Values already set in the environment win."""
    load_dotenv(PROJECT_ROOT / ".env")


def has_api_key() -> bool:
    load_environment()
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def current_model() -> str:
    load_environment()
    return os.environ.get("BOX3_MODEL", "").strip() or DEFAULT_MODEL


DEFAULT_AGENT_MODEL = "claude-sonnet-5-5"


def agent_model() -> str:
    """The model for the Advisor, the deep-dive writer and the checker."""
    load_environment()
    return os.environ.get("BOX3_AGENT_MODEL", "").strip() or DEFAULT_AGENT_MODEL


EDGE_RETRY_WAITS = (2, 5, 12)  # Seconds between retries of a transient network-edge error


def _is_edge_error(error: anthropic.APIStatusError) -> bool:
    """An HTML error page from the network edge (Cloudflare), not a JSON error from the API itself."""
    text = str(getattr(error, "message", "") or error).lower()
    return "<html" in text and ("cloudflare" in text or "bad request" in text or "gateway" in text)


def create_message(client: anthropic.Anthropic, **kwargs):
    """Make the request, turning SDK errors into messages a user can act on."""
    import time

    for wait in (*EDGE_RETRY_WAITS, None):
        try:
            return _create_once(client, **kwargs)
        except LLMError as e:
            cause = e.__cause__
            if wait is None or not isinstance(cause, anthropic.APIStatusError) or not _is_edge_error(cause):
                raise
            time.sleep(wait)
    raise AssertionError("unreachable")


def _create_once(client: anthropic.Anthropic, **kwargs):
    try:
        return client.messages.create(**kwargs)
    except anthropic.AuthenticationError as e:
        raise LLMError("The API key was rejected. Check ANTHROPIC_API_KEY in .env.") from e
    except anthropic.NotFoundError as e:
        raise LLMError(f"Model {kwargs['model']!r} wasn't found. Check BOX3_MODEL in .env.") from e
    except anthropic.RateLimitError as e:
        raise LLMError("Rate limit reached, even after retries. Try again shortly.") from e
    except anthropic.APIStatusError as e:
        if "credit balance" in str(e.message).lower():
            raise LLMError("Your Anthropic credit balance is too low. Add credit at console.anthropic.com.") from e
        if _is_edge_error(e):
            raise LLMError(
                f"Anthropic's network edge rejected the request ({e.status_code}) several times in a row. This is "
                "usually temporary: wait a minute and continue."
            ) from e
        raise LLMError(f"The Anthropic API returned an error ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMError(f"Couldn't reach the Anthropic API: {e}") from e


def strict_schema(response_model: type[BaseModel]) -> dict:
    """The model's JSON schema, tightened to what `strict: true` tools require."""

    def tighten(node):
        if isinstance(node, list):
            return [tighten(item) for item in node]
        if not isinstance(node, dict):
            return node
        tightened = {}
        for key, value in node.items():
            if key in ("default", "title"):
                continue
            if key in ("properties", "$defs"):  # maps of names, so don't read keys as keywords
                tightened[key] = {name: tighten(sub) for name, sub in value.items()}
            else:
                tightened[key] = tighten(value)
        if tightened.get("type") == "object":
            tightened["additionalProperties"] = False
            tightened["required"] = list(tightened.get("properties", {}))
        return tightened

    return tighten(response_model.model_json_schema())


def _reject_malformed_content(result: BaseModel) -> None:
    """
    Catches what a schema can't: in live runs Haiku sometimes put raw tool markup
    inside one string field and a placeholder in another, which is valid JSON but wrong.
    """

    def walk(value):
        if isinstance(value, dict):
            for item in value.values():
                yield from walk(item)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)
        elif isinstance(value, str):
            yield value

    for text in walk(result.model_dump()):
        if _TOOL_MARKUP.search(text):
            raise ValueError(
                "A field contains tool markup, such as a closing tag or <parameter>. "
                f"Put each value in its own field, as plain text. It starts: {text[:80]!r}"
            )
        if text.strip().lower() in _PLACEHOLDERS:
            raise ValueError("A field contains only placeholder text. Give the real value.")


def _with_retry_note(user_content: str, problem: str) -> str:
    return (
        f"{user_content}\n\nA previous attempt at this was rejected, so avoid repeating "
        f"this problem: {problem[:600]}"
    )


def _system_blocks(system_prompt: str, cached_context: str):
    """
    With shared context (the same evidence for several calls in a row), the context
    goes in a cached system block, so later calls read it from the cache cheaply.
    """
    if not cached_context:
        return system_prompt
    return [
        {"type": "text", "text": system_prompt},
        {"type": "text", "text": cached_context, "cache_control": {"type": "ephemeral"}},
    ]


def call_claude(
    system_prompt: str,
    user_content: str,
    response_model: type[ModelT],
    model: str | None = None,
    max_retries: int = 2,
    check: Callable[[ModelT], None] | None = None,
    usage: list | None = None,
    cached_context: str = "",
) -> ModelT:
    """
    Calls Claude and returns its answer validated against `response_model`.

    An invalid answer, or one that skips the tool, is retried up to `max_retries`
    times. Each retry starts a fresh request with a note about what went wrong,
    because in live runs Haiku tended to repeat a mistake it could see in its history.

    `check` can reject a valid answer for reasons the schema can't express, such as
    citing evidence that doesn't exist, by raising ValueError. If `usage` is given,
    each response's token usage is appended to it.

    Raises:
      RuntimeError if ANTHROPIC_API_KEY is not set.
      LLMError if the API fails, the model declines or gets cut off, or the
      answer is still invalid after retries.
    """
    if not has_api_key():
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Create a .env file (see "
            ".env.example) or export it in your shell before running."
        )

    model = model or current_model()
    client = anthropic.Anthropic()
    tool = {
        "name": TOOL_NAME,
        "description": f"Submit the final {response_model.__name__}.",
        "input_schema": strict_schema(response_model),
        "strict": True,
    }
    messages: list[dict] = [{"role": "user", "content": user_content}]
    last_problem = ""
    tool_choice = {"type": "tool", "name": TOOL_NAME, "disable_parallel_tool_use": True}

    for _ in range(max_retries + 1):
        request = dict(
            model=model,
            max_tokens=MAX_TOKENS,
            system=_system_blocks(system_prompt + _TOOL_INSTRUCTION, cached_context),
            messages=messages,
            tools=[tool],
        )
        # Note: strict mode limits schema size ("compiled grammar is too large"). Large
        # results are split into smaller schemas instead (see deep_dive.py), because
        # dropping strict mode let tool markup leak into fields in live runs.
        try:
            response = create_message(client, tool_choice=tool_choice, **request)
        except LLMError as e:
            rejected_forcing = (
                isinstance(e.__cause__, anthropic.BadRequestError)
                and "tool_choice" in str(e)
                and tool_choice["type"] == "tool"
            )
            if not rejected_forcing:
                raise
            tool_choice = {"type": "auto", "disable_parallel_tool_use": True}
            response = create_message(client, tool_choice=tool_choice, **request)

        if usage is not None:
            usage.append(response.usage)
        if response.stop_reason == "refusal":
            raise LLMError(f"Claude declined this request (request id {response._request_id}).")
        if response.stop_reason == "max_tokens":
            raise LLMError(f"The response hit the {MAX_TOKENS}-token limit before finishing.")

        tool_use = next((b for b in response.content if b.type == "tool_use"), None)

        if tool_use is None:
            last_problem = "the reply didn't call the tool"
            messages = [{"role": "user", "content": _with_retry_note(user_content, last_problem)}]
            continue

        try:
            result = response_model.model_validate(tool_use.input)
            _reject_malformed_content(result)
            if check:
                check(result)
            return result
        except ValueError as e:  # pydantic's ValidationError is a ValueError too
            last_problem = str(e)
            messages = [{"role": "user", "content": _with_retry_note(user_content, last_problem)}]

    raise LLMError(
        f"Claude's answer was still invalid after {max_retries} retr"
        f"{'y' if max_retries == 1 else 'ies'}: {last_problem}"
    )
