"""Read chat settings without importing models or changing the process environment."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "anthropic:claude-sonnet-5-5"
DEFAULT_EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_MANUAL = PROJECT_ROOT / "chatbot" / "lotus_exos_125_s1_driving_manual.md"


class ChatConfigurationError(ValueError):
    """An actionable message safe to show without exposing provider responses."""


@dataclass(frozen=True)
class ChatSettings:
    api_key: str = field(default="", repr=False)
    manual_path: Path = DEFAULT_MANUAL
    chat_model: str = DEFAULT_MODEL
    embed_model: str = DEFAULT_EMBED_MODEL
    top_k: int = 4
    timeout: int = 45

    @classmethod
    def from_env(cls, project_root: Path = PROJECT_ROOT) -> ChatSettings:
        # Re-read on each connection attempt so a key added later works on retry.
        from dotenv import dotenv_values

        root = Path(project_root).resolve()
        try:
            values = dict(dotenv_values(root / ".env", interpolate=False, encoding="utf-8-sig"))
        except (OSError, UnicodeError) as exc:
            raise ChatConfigurationError("Could not read .env. Save it as UTF-8 beside coach.py.") from exc
        values.update(os.environ)  # Explicit shell settings take precedence.

        def setting(name, default):
            return str(values.get(name) or default).strip()

        def integer(name, default, lower, upper):
            try:
                value = int(setting(name, str(default)))
                if lower <= value <= upper:
                    return value
            except ValueError:
                pass
            raise ChatConfigurationError(f"Set {name} to a whole number from {lower} to {upper} in .env.")

        model = setting("COACH_CHAT_MODEL", DEFAULT_MODEL)
        if model.startswith("claude-"):
            model = "anthropic:" + model
        if not model.startswith("anthropic:claude-"):
            raise ChatConfigurationError("Set COACH_CHAT_MODEL to an Anthropic model, such as " + DEFAULT_MODEL + ".")
        manual = Path(setting("COACH_MANUAL_PATH", "chatbot/lotus_exos_125_s1_driving_manual.md")).expanduser()
        return cls(
            api_key=setting("ANTHROPIC_API_KEY", ""),
            manual_path=(manual if manual.is_absolute() else root / manual).resolve(),
            chat_model=model,
            embed_model=setting("COACH_EMBED_MODEL", DEFAULT_EMBED_MODEL),
            top_k=integer("COACH_TOP_K", 4, 1, 8),
            timeout=integer("COACH_CHAT_TIMEOUT", 45, 5, 180),
        )

    def require_key(self) -> None:
        if not self.api_key:
            raise ChatConfigurationError(
                "Add ANTHROPIC_API_KEY to .env beside coach.py, then send your question again. "
                "You can copy .env.example to get started."
            )


def public_error(error: Exception) -> str:
    """Never show raw provider errors, which can echo request data or credentials."""
    if isinstance(error, ChatConfigurationError):
        return str(error)
    if isinstance(error, ImportError):
        return "Chat dependencies are missing. Run: python -m pip install -r requirements.txt"
    if isinstance(error, (FileNotFoundError, UnicodeError)):
        return "The manual could not be read. Check COACH_MANUAL_PATH in .env and save the manual as UTF-8."
    status = getattr(error, "status_code", None)
    if status in (401, 403):
        return "Anthropic rejected access. Check ANTHROPIC_API_KEY and your model access, then try again."
    if status == 429:
        return "Anthropic is rate limiting this request. Check your account limits or wait briefly, then retry."
    if status == 404:
        return "The chat model is unavailable. Check COACH_CHAT_MODEL and your Anthropic model access."
    if status == 400:
        return "Anthropic rejected the request. Check your API credit balance and COACH_CHAT_MODEL setting."
    if "timeout" in type(error).__name__.lower() or isinstance(error, TimeoutError):
        return "The chat request timed out. Check your connection and try again."
    if "connection" in type(error).__name__.lower():
        return "Could not connect to Anthropic. Check your internet connection and try again."
    if "recursion" in type(error).__name__.lower():
        return "The manual search took too many steps. Try a more specific question about one topic."
    return "Chat could not finish. Check your connection and .env settings, then try again."
