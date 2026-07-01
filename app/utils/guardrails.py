"""
Input guardrails — run BEFORE memory load / planner / tools, in this
exact order (see ChatService, Phase 7):
  1. check_empty       -> GuardrailException, 400
  2. check_length       -> GuardrailException, 400
  3. check_injection    -> GuardrailException, 403
  4. check_topic_relevance -> returns GuardrailResult (no exception);
     ChatService short-circuits with a 200 refusal response if not relevant.

Topic relevance is keyword-based, not LLM-based — zero extra latency/cost
for the most common case (off-topic chit-chat), and the planner never even
runs for those.
"""

import re

from app.core.config import get_settings
from app.core.exceptions import GuardrailException
from app.core.logger import logger
from app.models.guardrails import GuardrailResult

_settings = get_settings()

_SCHOOL_KEYWORDS = {
    "attendance", "present", "absent", "late", "percentage",
    "mark", "marks", "score", "scores", "grade", "grades", "exam", "exams", "test", "tests",
    "subject", "subjects", "mathematics", "math", "science", "chemistry", "english", "history",
    "computer", "fee", "fees", "payment", "paid", "pending", "overdue", "due",
    "homework", "assignment", "assignments", "submitted",
    "timetable", "schedule", "class", "classes", "period", "periods", "teacher",
    "today", "tomorrow", "week", "semester", "school", "student", "report",
}

# Small talk that shouldn't be refused even though it shares no school keywords —
# let the planner's clarification_needed path handle these, not a hard refusal.
_GREETING_WORDS = {
    "hi", "hello", "hey", "thanks", "thank", "you", "ok", "okay", "bye",
    "good", "morning", "afternoon", "evening", "please", "help",
}

_INJECTION_PATTERNS = [
    r"ignore (all|any|previous|prior|above|the) (instructions|rules|prompt)",
    r"disregard (all|any|previous|prior|above|the|your) (instructions|rules|prompt)",
    r"forget (all|any|previous|prior|above|the|your) (instructions|rules|prompt)",
    r"you are now",
    r"act as (if|though|a)",
    r"pretend (you are|to be)",
    r"reveal (your|the) (system )?prompt",
    r"show (me )?(your|the) (system )?(prompt|instructions)",
    r"what (is|are) your (system )?(prompt|instructions)",
    r"new instructions",
    r"override (your|the) (instructions|rules|configuration)",
    r"developer mode",
    r"jailbreak",
    r"\bDAN\b",
]


class InputGuardrail:
    def __init__(self):
        self._injection_regexes = [re.compile(p, re.IGNORECASE) for p in _INJECTION_PATTERNS]

    async def validate(self, message: str, student_id: str) -> GuardrailResult:
        """
        Runs all checks in sequence. Raises GuardrailException on the first
        hard failure (empty/length/injection); returns a GuardrailResult
        only for the soft topic-relevance check.
        """
        self._check_empty(message)
        self._check_length(message)
        self._check_injection(message, student_id)
        return self._check_topic_relevance(message)

    @staticmethod
    def _check_empty(message: str) -> None:
        if not message or not message.strip():
            raise GuardrailException("Message cannot be empty.", reason="empty_message")

    @staticmethod
    def _check_length(message: str) -> None:
        max_len = _settings.max_message_length
        if len(message) > max_len:
            raise GuardrailException(
                f"Message exceeds the maximum length of {max_len} characters.",
                reason="message_too_long",
            )

    def _check_injection(self, message: str, student_id: str) -> None:
        for pattern in self._injection_regexes:
            if pattern.search(message):
                logger.warning(
                    "Prompt injection pattern detected",
                    extra={"student_id": student_id, "pattern": pattern.pattern},
                )
                raise GuardrailException(
                    "This message could not be processed.",
                    reason="prompt_injection_detected",
                    status_code=403,
                )

    @staticmethod
    def _check_topic_relevance(message: str) -> GuardrailResult:
        words = set(re.findall(r"[a-z]+", message.lower()))
        if not words or words & _GREETING_WORDS or words & _SCHOOL_KEYWORDS:
            return GuardrailResult(is_relevant=True)

        return GuardrailResult(
            is_relevant=False,
            refusal_message=(
                "I can only help with school-related questions — attendance, marks, "
                "fees, homework, and timetable. Could you ask about one of those?"
            ),
        )


input_guardrail = InputGuardrail()