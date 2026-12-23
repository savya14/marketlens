import re
from functools import lru_cache
from ipaddress import IPv4Address, IPv6Address
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

# The SEC asks for a contact address in the User-Agent; this only checks that one is present.
_EMAIL_LIKE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
MIN_ADMIN_TOKEN_CHARS = 32


class Settings(BaseSettings):
    """Application settings, read from environment variables (and a local .env file)."""

    # A refused value is never shown: it may be a password, and the logs of GitHub's jobs are
    # public. GitHub hides only exact copies of a secret, not the shortened one pydantic prints.
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    database_url: PostgresDsn
    redis_url: RedisDsn
    log_level: LogLevel = "INFO"
    universe_file: Path = Path("config/universe.yaml")
    concept_map_file: Path = Path("config/concept_map.yaml")
    splits_file: Path = Path("config/splits.yaml")
    # The static token of /v1/admin/* until accounts exist (W7c). Unset: the routes answer
    # 503 (they fail closed). At least 32 characters.
    admin_token: SecretStr | None = None
    # Optional here so the API and migrations start without it; EdgarClient refuses to run without.
    sec_user_agent: str | None = None
    # 10 requests/second is the SEC's own limit; the default stays under it.
    sec_max_rps: float = Field(default=8, gt=0, le=10)
    raw_data_dir: Path = Path("data/raw")
    # Requests a minute one address may make to the public read routes, all together (TRD 8).
    public_rate_limit_per_minute: int = Field(default=120, ge=1)
    # Comma-separated addresses whose X-Forwarded-For is believed: Caddy's, and no other. Single
    # addresses, not ranges, so a neighbour on the same network is never trusted by accident.
    # NoDecode: pydantic-settings would otherwise expect a JSON list in the variable.
    trusted_proxy_ips: Annotated[tuple[IPv4Address | IPv6Address, ...], NoDecode] = ()
    # The addresses the web app's server connects from, written the same way. It renders pages for
    # every visitor, so its requests are counted in a bucket of their own (spec web-pages.md 2).
    web_server_ips: Annotated[tuple[IPv4Address | IPv6Address, ...], NoDecode] = ()
    web_rate_limit_per_minute: int = Field(default=1200, ge=1)
    # Whether the `io` worker fetches new data by itself when it starts and while it runs (spec
    # launch.md 5). On in a release only: the development copy never calls the SEC unasked.
    update_on_open: bool = False
    # Where alerts to the operator go (spec launch.md 6): a Discord webhook. Whoever has the URL can
    # post to the channel, so it is a secret. Unset: alerts are only logged.
    alert_webhook_url: SecretStr | None = None

    @field_validator("trusted_proxy_ips", "web_server_ips", mode="before")
    @classmethod
    def _split_addresses(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        return [part.strip() for part in value.split(",") if part.strip()]

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalise_log_level(cls, value: Any) -> Any:
        return value.upper() if isinstance(value, str) else value

    @field_validator("sec_user_agent", mode="before")
    @classmethod
    def _validate_sec_user_agent(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            return None
        if not _EMAIL_LIKE.search(value):
            raise ValueError("must include a contact email, e.g. 'MarketLens you@example.com'")
        return value

    @field_validator("admin_token", mode="before")
    @classmethod
    def _validate_admin_token(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            return None
        if len(value) < MIN_ADMIN_TOKEN_CHARS:
            raise ValueError(f"must be at least {MIN_ADMIN_TOKEN_CHARS} characters")
        return value

    @field_validator("alert_webhook_url", mode="before")
    @classmethod
    def _validate_alert_webhook_url(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            return None
        if not value.startswith(("https://", "http://")):
            raise ValueError("must be a URL that starts with https://")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
