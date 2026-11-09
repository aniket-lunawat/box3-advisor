"""
The control layer: rules every Advisor tool call goes through.

This is code, not a model. It never chooses what the agent does next. It only
enforces:
  - permission tiers (read, record, confirm)
  - limits on tool calls, turns and tokens per message
  - search privacy: the business's name and private details stay out of searches
  - fixed rules, such as a deep-dive needing a classification first
  - refusing a tool call that has already failed twice with the same input
  - an activity log of every call
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Literal

Tier = Literal["read", "record", "confirm"]

TIER_LABELS = {
    "read": "Read: changes nothing",
    "record": "Record: saves the agent's own work to history",
    "confirm": "Confirm: changes your data only after you click",
}

TOOL_TIERS: dict[str, Tier] = {
    "update_plan": "read",
    "ask_user": "read",
    "search_library": "read",
    "read_library_entry": "read",
    "research": "record",
    "research_trend": "record",
    "get_business": "read",
    "list_businesses": "read",
    "propose_business_profile": "confirm",
    "propose_fact": "confirm",
    "classify": "record",
    "score_value": "record",
    "system_review": "record",
    "build_roadmap": "record",
    "write_deep_dive": "record",
    "calculate_finance": "read",
    "build_deck": "read",
    "list_past_runs": "read",
    "get_run": "read",
    "watch_subject": "confirm",
    "check_watchlist": "record",
    # Investigation tools. They record the agent's own work, never the user's data.
    "identify_entity": "record",
    "record_findings": "record",
    "note_gaps": "record",
    "check_existing_adoption": "record",
    "record_opportunities": "record",
    "decide_opportunities": "record",
    "write_intelligence_report": "record",
    "get_report_section": "read",
    "recall_investigations": "read",
    "record_user_decision": "record",
}

MAX_FAILURES_PER_CALL = 2
PRIVATE_PHRASE_WORDS = 4

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into", "is",
    "it", "its", "of", "on", "or", "our", "the", "their", "this", "to", "we", "with",
}
# Profile fields that describe the business privately. Industry is left out:
# describing the industry in general terms is how the agent should search.
PRIVATE_FIELDS = (
    "what_it_does", "structure", "management_model", "objectives", "current_problem",
    "value_drivers", "value_chain_position", "income_statement_lines", "value_signoff",
)


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


@dataclass
class Limits:
    max_tool_calls: int = 30
    max_turns: int = 15
    # Measured in input-token equivalents (see Budget.add), per message.
    token_budget: int = field(default_factory=lambda: _env_int("BOX3_MESSAGE_TOKEN_BUDGET", 1_500_000))


@dataclass
class Budget:
    """
    Token use for one message. Cost differs by token type, so usage is weighted
    into input-token equivalents: output costs about 5 times input, cache writes
    1.25 times and cache reads a tenth, for current Claude models.
    """

    limit: int
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0

    def add(self, usage) -> None:
        self.input_tokens += getattr(usage, "input_tokens", 0) or 0
        self.output_tokens += getattr(usage, "output_tokens", 0) or 0
        self.cache_write_tokens += getattr(usage, "cache_creation_input_tokens", 0) or 0
        self.cache_read_tokens += getattr(usage, "cache_read_input_tokens", 0) or 0

    def add_counts(self, input_tokens: int = 0, output_tokens: int = 0) -> None:
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens

    @property
    def weighted(self) -> int:
        return int(
            self.input_tokens + 5 * self.output_tokens
            + 1.25 * self.cache_write_tokens + 0.1 * self.cache_read_tokens
        )

    @property
    def exceeded(self) -> bool:
        return self.weighted >= self.limit

    @property
    def share_used(self) -> float:
        return min(1.0, self.weighted / self.limit) if self.limit else 1.0

    def summary(self) -> dict:
        return {
            "input": self.input_tokens, "output": self.output_tokens,
            "cache_write": self.cache_write_tokens, "cache_read": self.cache_read_tokens,
            "weighted": self.weighted, "limit": self.limit,
        }


_LEGAL_SUFFIXES = {"inc", "incorporated", "corp", "corporation", "co", "company", "llc", "ltd", "limited", "plc",
                   "gmbh", "ag", "sa", "kgaa", "lp", "llp", "pvt", "group", "holdings", "the",
                   "associates", "partners", "international", "industries", "enterprises"}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _phrases(text: str, size: int = PRIVATE_PHRASE_WORDS) -> set[str]:
    """Runs of `size` words with at least two that aren't stopwords."""
    words = _words(text)
    found = set()
    for i in range(len(words) - size + 1):
        window = words[i:i + size]
        if sum(w not in _STOPWORDS for w in window) >= 2:
            found.add(" ".join(window))
    return found


def _field_text(value) -> str:
    if isinstance(value, (list, tuple)):
        return "\n".join(_field_text(v) for v in value)
    if hasattr(value, "model_dump"):
        return "\n".join(str(v) for v in value.model_dump().values())
    return str(value or "")


class PrivacyGuard:
    """
    Blocks searches that would send the business's private details to search
    services: its name, or any distinctive run of 4 words copied from its private
    profile fields. Anything the user put in the subject themselves is allowed.
    """

    def __init__(self, business=None, subject: str = "", extra_private: str = ""):
        subject_words = " ".join(_words(subject))
        name = (getattr(business, "name", "") or "").strip().lower()
        self.name = name if len(name) >= 3 and name not in subject.lower() else ""
        # Spellings to catch: words in order ("acme corp"), squashed ("acmecorp"), and the name
        # without a legal suffix ("acme" for "Acme Corp, Inc.").
        words = _words(self.name)
        self.name_forms = set()
        # The full name, then with trailing legal suffixes dropped one at a time:
        # "acme corp inc", "acme corp", "acme", each also written as one word.
        trimmed = list(words)
        while trimmed:
            if len("".join(trimmed)) >= 4 or trimmed == words:
                self.name_forms |= {" ".join(trimmed), "".join(trimmed)}
            if trimmed[-1] not in _LEGAL_SUFFIXES:
                break
            trimmed = trimmed[:-1]
        self.name_forms = {f for f in self.name_forms if len(f) >= 3} if self.name else set()
        private: set[str] = set()
        for name_ in PRIVATE_FIELDS:
            private |= _phrases(_field_text(getattr(business, name_, "")))
        # Confidential context the user uploaded or typed for an investigation.
        private |= _phrases(extra_private)
        self.phrases = {p for p in private if p not in subject_words}

    def check(self, query: str) -> str | None:
        """Returns why the search is blocked, or None if it's fine."""
        tokens = _words(query)
        spaced = f" {' '.join(tokens)} "
        # Whole words and runs of 2 to 3 adjacent words written together ("acme corp" as "acmecorp"),
        # never letters inside a word: "acmes" isn't "acme".
        joined = set(tokens) | {"".join(tokens[i:i + n]) for n in (2, 3) for i in range(len(tokens) - n + 1)}
        if self.name and (self.name in query.lower() or any(
            f" {form} " in spaced or (" " not in form and form in joined) for form in self.name_forms
        )):
            return (
                "That search includes the business's name, which must stay private. "
                "Search for the subject or industry instead."
            )
        normalized = " ".join(_words(query))
        leaked = next((p for p in sorted(self.phrases) if p in normalized), None)
        if leaked:
            return (
                f'That search copies a private detail from the business profile ("{leaked}"), '
                "which must stay private. Describe the industry or problem in general terms instead."
            )
        return None


def _list_summary(tool_input: dict) -> str:
    """For tools that take a list (findings, gaps, opportunities), say how many items."""
    for name, value in tool_input.items():
        if isinstance(value, list) and value:
            return f"{len(value)} {name}"
    return ""


def call_key(tool: str, tool_input: dict) -> str:
    return f"{tool}:{json.dumps(tool_input, sort_keys=True, default=str)}"


@dataclass
class ActivityEntry:
    at: str
    tool: str
    tier: Tier
    target: str
    outcome: str
    ok: bool = True
    why: str = ""


@dataclass
class RunState:
    """What the Advisor has produced so far in this conversation, for the fixed rules."""

    run_id: str | None = None
    subject: str = ""
    box: int | None = None
    has_value_score: bool = False
    has_review: bool = False


def check_rules(tool: str, state: RunState) -> str | None:
    """The rules fixed in code. Returns why a call is refused, or None."""
    needs_classification = {"score_value", "system_review", "build_roadmap", "write_deep_dive", "build_deck"}
    if tool in needs_classification and not state.run_id:
        return "Classify the subject first: this step builds on the Box 1/2/3 call."
    if tool == "build_roadmap":
        if state.box != 3:
            return f"Roadmaps are only for Box 3 bets, and this one came back as Box {state.box}."
        if not state.has_review:
            return "Run the system review first: the roadmap builds on it."
    if tool == "write_deep_dive" and not state.has_value_score:
        return "Score the value equation first (score_value): the deep-dive has to agree with it."
    return None


class Controller:
    """One per message. The Advisor asks it before and after every tool call."""

    def __init__(self, limits: Limits | None = None, privacy: PrivacyGuard | None = None,
                 state: RunState | None = None, failures: dict[str, int] | None = None):
        self.limits = limits or Limits()
        self.budget = Budget(self.limits.token_budget)
        self.privacy = privacy or PrivacyGuard()
        self.state = state or RunState()
        self.tool_calls = 0
        self.turns = 0
        # Shared with the conversation, so a call that keeps failing is refused across
        # messages too. Cleared when new evidence arrives, because then a retry can work.
        self.failures: dict[str, int] = failures if failures is not None else {}
        self.log: list[ActivityEntry] = []

    @property
    def out_of_budget(self) -> bool:
        return (
            self.budget.exceeded
            or self.tool_calls >= self.limits.max_tool_calls
            or self.turns >= self.limits.max_turns
        )

    def stop_reason(self) -> str:
        if self.budget.exceeded:
            return "the spending cap for one message"
        if self.tool_calls >= self.limits.max_tool_calls:
            return f"the limit of {self.limits.max_tool_calls} tool calls"
        if self.turns >= self.limits.max_turns:
            return f"the limit of {self.limits.max_turns} turns"
        return ""

    def before(self, tool: str, tool_input: dict) -> str | None:
        """Returns why the call is refused, or None to go ahead."""
        if tool not in TOOL_TIERS:
            return f"There's no tool called {tool}."
        if self.tool_calls >= self.limits.max_tool_calls or self.budget.exceeded:
            return f"Stopped: reached {self.stop_reason()}. Summarize what you have now."
        if self.failures.get(call_key(tool, tool_input), 0) >= MAX_FAILURES_PER_CALL:
            return "This exact call has already failed twice. Try a different approach or input."
        rule = check_rules(tool, self.state)
        if rule:
            return rule
        self.tool_calls += 1
        return None

    def privacy_check(self, query: str) -> str | None:
        return self.privacy.check(query)

    def record(self, tool: str, tool_input: dict, outcome: str, ok: bool = True, why: str = "",
               strike: bool = True) -> ActivityEntry:
        if not ok and strike:
            key = call_key(tool, tool_input)
            self.failures[key] = self.failures.get(key, 0) + 1
        target = str(
            tool_input.get("query") or tool_input.get("question") or tool_input.get("subject")
            or tool_input.get("topic") or tool_input.get("field") or tool_input.get("technology")
            or tool_input.get("canonical_name") or tool_input.get("key") or _list_summary(tool_input)
        )[:200]
        entry = ActivityEntry(
            at=datetime.now(timezone.utc).isoformat(), tool=tool, tier=TOOL_TIERS.get(tool, "read"),
            target=target, outcome=outcome[:500], ok=ok, why=why[:300],
        )
        self.log.append(entry)
        return entry

    def log_as_dicts(self) -> list[dict]:
        return [asdict(e) for e in self.log]
