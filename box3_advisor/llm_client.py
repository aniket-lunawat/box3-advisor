"""
Wraps the Anthropic API call that every Level 3 step uses to turn gathered
evidence into a structured, schema-validated result.

NOT YET IMPLEMENTED — this is a stub with the intended interface and a
TODO list. Build this FIRST (see docs/LEVEL3_SPEC.md section 10) and prove
it works with a trivial example before wiring it into classify.py /
system_review.py / roadmap.py.

Requires:
  pip install anthropic python-dotenv
  export ANTHROPIC_API_KEY=... (or put it in a .env file, see .env.example)
"""

from __future__ import annotations

import os
from typing import TypeVar

from pydantic import BaseModel

ModelT = TypeVar("ModelT", bound=BaseModel)

DEFAULT_MODEL = "claude-sonnet-4-5"  # TODO: confirm current model name/id
# at console.anthropic.com/docs/models-overview before building — this
# changes over time and the spec was written without live API access.


def call_claude(
    system_prompt: str,
    user_content: str,
    response_model: type[ModelT],
    model: str = DEFAULT_MODEL,
    max_retries: int = 1,
) -> ModelT:
    """
    Calls Claude with a forced tool-use schema matching `response_model`,
    so the response is guaranteed-structured rather than free text to be
    regex-parsed.

    TODO (build this):
      1. `from anthropic import Anthropic`
      2. client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
      3. Build a tool definition from response_model.model_json_schema()
         — name it e.g. "submit_result", force tool_choice to it.
      4. Call client.messages.create(..., tools=[tool], tool_choice=...)
      5. Extract the tool_use block's `input` dict, validate with
         response_model.model_validate(...).
      6. On a pydantic.ValidationError, retry up to `max_retries` times,
         appending the validation error message to the prompt so the
         model can correct itself.
      7. Raise a clear exception (not a silent None) if it still fails
         after retries — callers (classify.py etc.) should surface this
         to the dashboard, not swallow it.

    Raises:
      RuntimeError if ANTHROPIC_API_KEY is not set (check this up front,
      fail fast with a clear message rather than a cryptic auth error deep
      in the anthropic SDK).
    """
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Create a .env file (see "
            ".env.example) or export it in your shell before running."
        )
    raise NotImplementedError(
        "llm_client.call_claude is a stub — implement per the TODO above "
        "before building classify.py / system_review.py / roadmap.py on "
        "top of it. See docs/LEVEL3_SPEC.md section 3."
    )
