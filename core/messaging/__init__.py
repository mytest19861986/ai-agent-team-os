"""Structured agent-to-agent messaging and group discussion."""

from core.messaging.service import (
    DECISION_RE,
    DiscussionService,
    MessageBudgetExceeded,
    MessageService,
    VOTE_RE,
    serialize_message,
)

__all__ = [
    "DECISION_RE",
    "DiscussionService",
    "MessageBudgetExceeded",
    "MessageService",
    "VOTE_RE",
    "serialize_message",
]
