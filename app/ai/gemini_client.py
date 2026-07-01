
import time
from dataclasses import dataclass

from google import genai
from google.genai import types

from app.core.config import get_settings
from app.core.exceptions import AIServiceException
from app.core.logger import logger

from app.models.ai_config import GeminiResult


_settings = get_settings()

MAX_RETRIES = 1        # retries per key before switching
BASE_DELAY = 1.5        # seconds, doubles on each retry (exponential backoff)
MIN_RESPONSE_LENGTH = 10


def _init_client(api_key: str | None, label: str) -> genai.Client | None:
    if not api_key or not api_key.strip():
        logger.warning(f"Gemini {label} key not configured — client disabled")
        return None
    try:
        client = genai.Client(api_key=api_key.strip())
        logger.info(
            f"Gemini {label} client initialized",
            extra={"model": _settings.gemini_model},
        )
        return client
    except Exception as e:
        logger.error(
            f"Gemini {label} client init failed",
            extra={"error": str(e)},
        )
        return None


# Initialized once at import time
_primary_client = _init_client(_settings.gemini_api_key, "primary")
_backup_client = _init_client(_settings.gemini_api_key_backup, "backup")


def _build_contents(prompt: str, messages: list[dict] | None) -> list | str:
    """
    Builds the `contents` payload for generate_content.

    If `messages` (prior conversation turns) is provided, it is converted
    into Gemini's multi-turn content format and the current `prompt` is
    appended as the final user turn. Otherwise, falls back to a plain
    single-turn string — identical behavior to the original wrapper.

    Expected message shape: {"role": "user" | "assistant", "content": str}
    Gemini expects role "model" instead of "assistant", translated here.
    """
    if not messages:
        return prompt

    contents = []
    for msg in messages:
        role = "model" if msg.get("role") == "assistant" else "user"
        text = msg.get("content", "")
        if text:
            contents.append(types.Content(role=role, parts=[types.Part(text=text)]))

    contents.append(types.Content(role="user", parts=[types.Part(text=prompt)]))
    return contents


def generate(
    prompt: str,
    system_instruction: str = "",
    max_tokens: int = 500,
    temperature: float = 0.3,
    thinking_budget: int = 0,
    messages: list[dict] | None = None,
    response_schema: type | None = None,
) -> GeminiResult:
    """
    Call Gemini with automatic key failover and retry.

    Args:
        prompt: the current user message / instruction.
        system_instruction: system-level prompt (role, rules, schema, examples).
        max_tokens: output token cap.
        temperature: sampling temperature.
        thinking_budget: max tokens reserved for internal reasoning before the
                  visible answer. 0 disables thinking (fastest, most predictable
                  for structured JSON output like the planner); -1 lets the
                  model decide automatically. Without a cap, thinking tokens
                  can consume the entire max_output_tokens budget, leaving no
                  room for the actual answer regardless of how high max_tokens
                  is set — keep this explicit for every call.
        messages: optional prior conversation turns for multi-turn context,
                  e.g. sliding-window memory. Each item: {"role", "content"}.
        response_schema: optional Pydantic BaseModel class. When provided,
                  Gemini is constrained at the API level to return JSON
                  matching this schema (response_mime_type is set to
                  application/json automatically) — no "return ONLY JSON"
                  prompting needed, and no manual json.loads()/regex cleanup
                  of markdown fences or preamble text. result.text will be
                  a JSON string parseable directly into the schema, e.g.
                  MyModel.model_validate_json(result.text).

    Raises:
        AIServiceException: if all keys fail and no response was produced.
    """
    clients = [
        ("primary", _primary_client),
        ("backup", _backup_client),
    ]

    contents = _build_contents(prompt, messages)

    last_error: str = "No clients configured"
    total_retries = 0

    for key_label, client in clients:
        if client is None:
            continue

        for attempt in range(MAX_RETRIES + 1):
            try:
                logger.info(
                    "Gemini request started",
                    extra={
                        "key": key_label,
                        "attempt": attempt + 1,
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                        "thinking_budget": thinking_budget,
                        "prompt_length": len(prompt),
                        "history_turns": len(messages) if messages else 0,
                        "structured_output": response_schema.__name__ if response_schema else None,
                    },
                )

                config_kwargs = dict(
                    system_instruction=system_instruction or None,
                    max_output_tokens=max_tokens,
                    temperature=temperature,
                    thinking_config=types.ThinkingConfig(
                        thinking_budget=thinking_budget
                    ),
                )
                if response_schema is not None:
                    config_kwargs["response_mime_type"] = "application/json"
                    config_kwargs["response_schema"] = response_schema

                response = client.models.generate_content(
                    model=_settings.gemini_model,
                    contents=contents,
                    config=types.GenerateContentConfig(**config_kwargs),
                )

                # Truncation guard
                if response.candidates:
                    candidate = response.candidates[0]
                    finish_reason = getattr(candidate, "finish_reason", None)
                    if finish_reason and finish_reason.name == "MAX_TOKENS":
                        logger.warning(
                            "Gemini response truncated at max_tokens",
                            extra={"key": key_label, "max_tokens": max_tokens},
                        )

                tokens_used = 0
                try:
                    meta = getattr(response, "usage_metadata", None)
                    if meta:
                        tokens_used = getattr(meta, "total_token_count", 0) or (
                            getattr(meta, "prompt_token_count", 0)
                            + getattr(meta, "candidates_token_count", 0)
                        )
                except Exception:
                    pass  # tokens are informational, never block the response

                # Text extraction
                text = ""
                if hasattr(response, "text") and response.text:
                    text = response.text.strip()
                elif response.candidates:
                    parts = response.candidates[0].content.parts
                    text = "".join(
                        part.text
                        for part in parts
                        if hasattr(part, "text") and part.text
                    ).strip()

                if not text or len(text) < MIN_RESPONSE_LENGTH:
                    logger.warning(
                        "Gemini returned empty or too-short response",
                        extra={
                            "key": key_label,
                            "response_length": len(text),
                            "min_required": MIN_RESPONSE_LENGTH,
                        },
                    )
                    raise AIServiceException(
                        "AI returned an incomplete response. Please try again.",
                        provider=key_label,
                    )

                logger.info(
                    "Gemini request succeeded",
                    extra={
                        "key": key_label,
                        "tokens_used": tokens_used,
                        "response_length": len(text),
                        "retries": total_retries,
                    },
                )

                return GeminiResult(
                    text=text,
                    tokens_used=tokens_used,
                    key_used=key_label,
                    retries=total_retries,
                )

            except AIServiceException:
                raise  # empty response — don't retry, it's not transient

            except Exception as e:
                error_msg = str(e)
                last_error = error_msg
                total_retries += 1

                is_transient = "503" in error_msg or "UNAVAILABLE" in error_msg
                is_quota = "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg

                logger.warning(
                    "Gemini request error",
                    extra={
                        "key": key_label,
                        "attempt": attempt + 1,
                        "is_transient": is_transient,
                        "is_quota": is_quota,
                        "error": error_msg,
                    },
                )

                if is_transient and attempt < MAX_RETRIES:
                    delay = BASE_DELAY * (2 ** attempt)
                    logger.info(
                        "Retrying after transient error",
                        extra={"delay_seconds": delay, "key": key_label},
                    )
                    time.sleep(delay)
                    continue

                if is_quota or is_transient:
                    # Exhausted retries on this key — try backup
                    logger.warning(
                        "Gemini key exhausted — switching",
                        extra={"from_key": key_label, "error": error_msg},
                    )
                    break

                # Non-retryable error (bad request, invalid key, etc.)
                logger.error(
                    "Gemini non-retryable error",
                    extra={"key": key_label, "error": error_msg},
                )
                raise AIServiceException(
                    f"Gemini request failed: {error_msg}",
                    provider=key_label,
                )

    # All keys exhausted
    logger.error(
        "All Gemini keys failed",
        extra={"last_error": last_error, "total_retries": total_retries},
    )
    raise AIServiceException(
        f"AI service unavailable. Last error: {last_error}",
        provider="all",
    )


def is_available() -> bool:
    return _primary_client is not None or _backup_client is not None