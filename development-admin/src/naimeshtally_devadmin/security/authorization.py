"""Role and development-mode authorization decisions."""

from __future__ import annotations

from dataclasses import dataclass

from ..config import AppConfig, DevAuthorization


class AuthorizationError(RuntimeError):
    pass


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    reason: str


def is_admin(user: dict | None) -> bool:
    return bool(user and user.get("role") == "admin" and not user.get("disabled"))


def can_read_diagnostics(user: dict | None) -> bool:
    return bool(
        user
        and not user.get("disabled")
        and user.get("role") in {"admin", "developer"}
    )


def dev_mode_active(config: AppConfig, authorization: DevAuthorization) -> bool:
    return config.mode == "development" and authorization.enabled


def require_admin(user: dict | None) -> None:
    if not is_admin(user):
        raise AuthorizationError("administrator role required")


def require_diagnostics_access(user: dict | None) -> None:
    if not can_read_diagnostics(user):
        raise AuthorizationError("authenticated user required")


def require_dev_mode(config: AppConfig, authorization: DevAuthorization) -> None:
    if not dev_mode_active(config, authorization):
        raise AuthorizationError(
            "development mode is disabled; refusing to expose administration APIs"
        )


def check_dev_admin(
    user: dict | None,
    config: AppConfig,
    authorization: DevAuthorization,
) -> AuthorizationDecision:
    if config.mode != "development" or not authorization.enabled:
        return AuthorizationDecision(
            allowed=False,
            reason="development mode is disabled",
        )
    if not is_admin(user):
        return AuthorizationDecision(
            allowed=False,
            reason="administrator role required",
        )
    return AuthorizationDecision(allowed=True, reason="development administrator")
