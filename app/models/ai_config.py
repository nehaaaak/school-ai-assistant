"""
Internal models for the raw Gemini client layer.
"""

from dataclasses import dataclass


@dataclass
class GeminiResult:
    """Result of a single successful Gemini generate_content call."""

    text: str
    tokens_used: int
    key_used: str       # "primary" or "backup"
    retries: int         # total retry attempts 