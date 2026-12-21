from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Optional
import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


class LLMDiagnostics:
    """Tracks structured diagnostic metrics and events for LLM calls and fallbacks."""

    def __init__(self) -> None:
        self.total_calls: int = 0
        self.successful_calls: int = 0
        self.failed_calls: int = 0
        self.retries_attempted: int = 0
        self.fallback_activations: int = 0
        self.last_error: Optional[str] = None
        self.last_fallback_reason: Optional[str] = None
        self.last_fallback_time: Optional[str] = None
        self.last_success_time: Optional[str] = None
        self.events: list[dict[str, Any]] = []

    def record_success(self, model: str) -> None:
        self.total_calls += 1
        self.successful_calls += 1
        now = datetime.now(timezone.utc).isoformat()
        self.last_success_time = now
        self._add_event("SUCCESS", model, f"Successfully received structured JSON from {model}", now)

    def record_retry(self, model: str, attempt: int, delay_seconds: float, error: str) -> None:
        self.retries_attempted += 1
        now = datetime.now(timezone.utc).isoformat()
        self._add_event(
            "RETRY",
            model,
            f"Attempt {attempt} failed ({error}). Retrying in {delay_seconds:.1f}s with exponential backoff.",
            now,
        )

    def record_fallback(self, reason: str, model: Optional[str] = None) -> None:
        self.total_calls += 1
        self.failed_calls += 1
        self.fallback_activations += 1
        self.last_error = reason
        self.last_fallback_reason = reason
        now = datetime.now(timezone.utc).isoformat()
        self.last_fallback_time = now
        self._add_event("FALLBACK_ACTIVATION", model or "none", f"Activated rule-based fallback. Reason: {reason}", now)
        logger.warning(f"[LLM FALLBACK EVENT] Model={model or 'none'} Reason={reason}")

    def _add_event(self, event_type: str, model: str, details: str, timestamp: str) -> None:
        self.events.insert(
            0,
            {
                "timestamp": timestamp,
                "event_type": event_type,
                "model": model,
                "details": details,
            },
        )
        if len(self.events) > 50:
            self.events.pop()

    def get_summary(self) -> dict[str, Any]:
        return {
            "total_calls": self.total_calls,
            "successful_calls": self.successful_calls,
            "failed_calls": self.failed_calls,
            "retries_attempted": self.retries_attempted,
            "fallback_activations": self.fallback_activations,
            "success_rate": (
                f"{(self.successful_calls / self.total_calls) * 100:.1f}%"
                if self.total_calls > 0
                else "N/A"
            ),
            "last_error": self.last_error,
            "last_fallback_reason": self.last_fallback_reason,
            "last_fallback_time": self.last_fallback_time,
            "last_success_time": self.last_success_time,
            "recent_events": self.events[:15],
        }


# Global diagnostics singleton
llm_diagnostics = LLMDiagnostics()


class LLMClient:
    """Base interface for LLM client."""

    def generate_json(self, prompt: str, schema_desc: Optional[str] = None) -> dict[str, Any]:
        raise NotImplementedError


class GeminiClient(LLMClient):
    """Google Gemini API client using official REST endpoint with structured JSON mode
    and exponential backoff retry hardening.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: float = 6.0,
        max_retries: int = 2,
        base_backoff_seconds: float = 1.0,
    ) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.model = model or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self._disabled = False

    @property
    def is_available(self) -> bool:
        return not self._disabled and bool(self.api_key and len(self.api_key.strip()) > 10)

    def generate_json(self, prompt: str, schema_desc: Optional[str] = None) -> dict[str, Any]:
        if not self.is_available:
            llm_diagnostics.record_fallback("GEMINI_API_KEY not configured or client disabled")
            raise ValueError("GEMINI_API_KEY is not configured or is disabled.")

        models_to_try = [self.model, os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite")]
        candidate_models = list(dict.fromkeys(models_to_try))

        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "response_mime_type": "application/json",
                "temperature": 0.1,
                "topP": 0.95,
                "maxOutputTokens": 2048,
            },
        }

        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }

        last_error = None
        for mod in candidate_models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mod}:generateContent"

            # Exponential backoff retry loop (attempt 0 = initial, attempts 1..max_retries = retries)
            for attempt in range(self.max_retries + 1):
                try:
                    with httpx.Client(timeout=self.timeout_seconds) as client:
                        response = client.post(url, headers=headers, json=payload)
                        if response.status_code == 200:
                            data = response.json()
                            candidates = data.get("candidates", [])
                            if not candidates:
                                raise ValueError("Gemini returned no candidates.")

                            raw_text = "".join(part.get("text", "") for part in candidates[0].get("content", {}).get("parts", []) if not part.get("thought")).strip()
                            if raw_text.startswith("```"):
                                raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
                                raw_text = re.sub(r"\s*```$", "", raw_text)

                            result_dict = json.loads(raw_text)
                            if not isinstance(result_dict, dict):
                                raise ValueError("Expected a JSON object from Gemini.")
                            llm_diagnostics.record_success(mod)
                            return result_dict

                        elif response.status_code in (401, 403):
                            # Non-retryable auth or quota limit
                            msg = f"Gemini API auth/limit error ({response.status_code})"
                            logger.warning(f"{msg}. Disabling LLM for current session and using fallback.")
                            self._disabled = True
                            llm_diagnostics.record_fallback(msg, mod)
                            raise RuntimeError(msg)

                        elif response.status_code in (400, 404):
                            # Model not found, move to next model without retrying this candidate
                            last_error = f"Model {mod} rejected the configured request"
                            break
                        else:
                            last_error = f"Gemini API HTTP {response.status_code}"

                except (httpx.TimeoutException, httpx.NetworkError) as transient_err:
                    last_error = f"Transient network/timeout error: {transient_err}"
                except Exception as e:
                    if self._disabled:
                        raise
                    last_error = str(e)

                # If we have retry attempts remaining, back off exponentially
                if attempt < self.max_retries:
                    delay = self.base_backoff_seconds * (2 ** attempt)
                    llm_diagnostics.record_retry(mod, attempt + 1, delay, str(last_error))
                    time.sleep(delay)

        final_err = f"Gemini API request failed after {self.max_retries} retries: {last_error}"
        llm_diagnostics.record_fallback(final_err, candidate_models[0])
        raise RuntimeError(final_err)


class MockLLMClient(LLMClient):
    """Deterministic fallback mock client for unit tests and offline use."""

    def generate_json(self, prompt: str, schema_desc: Optional[str] = None) -> dict[str, Any]:
        return {}


def get_llm_client() -> GeminiClient:
    """Returns configured GeminiClient instance."""
    return GeminiClient()
