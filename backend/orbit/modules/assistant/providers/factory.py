"""Chooses the provider for a user from their preferences, their own key and the server's settings."""

from __future__ import annotations

from dataclasses import dataclass

from orbit.core.config import settings
from orbit.core.security import decrypt
from orbit.modules.accounts.models import User
from orbit.modules.accounts.service import prefs as user_prefs

from . import addresses
from .anthropic_provider import DEFAULT_MODEL, AnthropicProvider
from .base import Provider
from .openai_provider import OpenAIProvider


@dataclass(frozen=True, slots=True)
class Choice:
    """A provider that could be built, or with `problem` set the reason why there is none."""

    kind: str = ""  # anthropic|openai, empty when the assistant works without a model
    model: str = ""
    base_url: str = ""
    api_key: str = ""
    own: bool = False  # configured by the user rather than by the server's administrator
    problem: str = ""


def choose(user: User) -> Choice:
    """Decide without contacting anybody."""
    prefs = user_prefs(user).assistant
    if prefs.provider == "none" or not prefs.enabled:
        return Choice()
    if prefs.provider == "server" or not settings().llm_user_providers:
        s = settings()
        if not s.llm_provider:
            return Choice()
        return _checked(Choice(s.llm_provider, s.llm_model.strip(), addresses.clean(s.llm_base_url), s.llm_api_key.strip()))
    key = decrypt(user.llm_api_key_enc) or ""
    return _checked(Choice(prefs.provider, prefs.model.strip(), addresses.clean(prefs.base_url), key, own=True))


def _checked(c: Choice) -> Choice:
    if not c.api_key and not c.base_url:
        return Choice(c.kind, c.model, own=c.own, problem="ai_key_missing")
    if c.kind == "openai" and not c.model:
        return Choice(c.kind, own=c.own, problem="ai_model_missing")
    if c.kind == "anthropic" and not c.model:
        return Choice(c.kind, DEFAULT_MODEL, c.base_url, c.api_key, c.own)
    return c


def build(choice: Choice) -> Provider | None:
    """Raises `OrbitError` when the address must not be contacted. The caller closes the provider."""
    if not choice.kind or choice.problem:
        return None
    if choice.base_url:
        addresses.check(choice.base_url, trusted=not choice.own)
    if choice.kind == "anthropic":
        return AnthropicProvider(choice.api_key, choice.model, choice.base_url)
    return OpenAIProvider(choice.model, choice.api_key, choice.base_url)


def provider_for(user: User) -> Provider | None:
    """The user's model, or None when everything has to work without one."""
    return build(choose(user))
