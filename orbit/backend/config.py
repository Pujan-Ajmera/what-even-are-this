"""Configuration for Orbit.

Settings come from two places, in priority order:

1. Environment variables / ``.env`` (handled by pydantic-settings)
2. ``config.yaml`` at the repository root (handled here, for the parts that are
   nicer to express as a file: tool toggles, command allow/deny lists, ...)

Nothing here requires an API key or a cloud service. Everything runs locally.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/config.py -> backend/ -> orbit/
BACKEND_DIR = Path(__file__).resolve().parent
ORBIT_DIR = BACKEND_DIR.parent
PROJECT_ROOT = ORBIT_DIR.parent

CONFIG_YAML_PATH = Path(os.environ.get("ORBIT_CONFIG", ORBIT_DIR / "config.yaml"))
ENV_PATH = ORBIT_DIR / ".env"


class Settings(BaseSettings):
    """Environment-driven settings (``.env`` / real environment variables)."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Ollama -----------------------------------------------------------
    ollama_host: str = "http://localhost:11434"
    default_model: str = "glm3.5:4b"

    # --- HTTP server ------------------------------------------------------
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    frontend_origin: str = "http://localhost:5173"

    # --- Agent defaults ---------------------------------------------------
    temperature: float = 0.2
    num_ctx: int = 8192
    max_steps: int = 25
    system_prompt_extra: str = ""
    request_timeout: float = 600.0

    # --- Storage ----------------------------------------------------------
    # Where the SQLite database lives. Defaults to <orbit>/orbit.db
    database_url: str = ""

    # --- Misc -------------------------------------------------------------
    log_level: str = "info"

    @property
    def database_path(self) -> Path:
        if self.database_url:
            raw = self.database_url
            for prefix in ("sqlite:///", "sqlite://"):
                if raw.startswith(prefix):
                    raw = raw[len(prefix) :]
            return Path(raw).expanduser().resolve()
        return ORBIT_DIR / "orbit.db"


class ToolsConfig(BaseModel):
    """Per-tool enable/disable switches (see config.yaml)."""

    enabled: list[str] = Field(default_factory=list)
    disabled: list[str] = Field(default_factory=list)


class SafetyConfig(BaseModel):
    """Command policy. ``blocked`` is a hard blocklist that can never be approved."""

    blocked_commands: list[str] = Field(default_factory=list)
    allow_commands: list[str] = Field(default_factory=list)
    deny_commands: list[str] = Field(default_factory=list)
    # Extra regexes appended to the always-active hard blocklist.
    blocked_patterns: list[str] = Field(default_factory=list)


class AgentConfig(BaseModel):
    default_mode: Literal["plan", "fast", "normal"] = "normal"
    default_approval: Literal["ask", "auto_edits", "full_auto"] = "auto_edits"
    max_steps: int = 25
    num_ctx: int = 8192
    temperature: float = 0.2
    # Approximate character budget kept for tool results before truncation.
    tool_result_char_limit: int = 6000
    summarize_at_ratio: float = 0.75


class WorkspaceConfig(BaseModel):
    default_root: str = ""
    ignored_dirs: list[str] = Field(default_factory=list)


class YamlConfig(BaseModel):
    tools: ToolsConfig = Field(default_factory=ToolsConfig)
    safety: SafetyConfig = Field(default_factory=SafetyConfig)
    agent: AgentConfig = Field(default_factory=AgentConfig)
    workspace: WorkspaceConfig = Field(default_factory=WorkspaceConfig)


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        if not isinstance(data, dict):
            return {}
        return data
    except Exception:
        # A broken config.yaml must never stop the server from booting.
        return {}


class Config:
    """Combined settings object used throughout the backend."""

    def __init__(self, settings: Settings | None = None, yaml_path: Path | None = None) -> None:
        self.settings = settings or Settings()
        self.yaml_path = yaml_path or CONFIG_YAML_PATH
        self.yaml = YamlConfig.model_validate(_load_yaml(self.yaml_path))

    # Convenience accessors -------------------------------------------------
    @property
    def ollama_host(self) -> str:
        return self.settings.ollama_host.rstrip("/")

    @property
    def default_model(self) -> str:
        return self.settings.default_model

    @property
    def temperature(self) -> float:
        return self.yaml.agent.temperature if self.yaml.agent.temperature is not None else self.settings.temperature

    @property
    def num_ctx(self) -> int:
        return self.yaml.agent.num_ctx or self.settings.num_ctx

    @property
    def max_steps(self) -> int:
        return self.yaml.agent.max_steps or self.settings.max_steps

    @property
    def data_dir_name(self) -> str:
        return ".orbit"

    def tool_enabled(self, name: str) -> bool:
        cfg = self.yaml.tools
        if name in cfg.disabled:
            return False
        if cfg.enabled and name not in cfg.enabled:
            return False
        return True

    def reload(self) -> None:
        self.yaml = YamlConfig.model_validate(_load_yaml(self.yaml_path))


@lru_cache(maxsize=1)
def get_config() -> Config:
    return Config()


def reset_config_cache() -> None:
    get_config.cache_clear()
