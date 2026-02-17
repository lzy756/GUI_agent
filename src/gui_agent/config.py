from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import os

import yaml


@dataclass
class AppConfig:
    api_base_url: str
    api_key: str
    model: str
    timeout: float
    max_rounds: int
    temperature: float
    monitor_id: int
    enable_thinking: bool | None
    trust_env_proxy: bool


def _read_yaml(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError("配置文件格式错误，根节点必须是对象")
    return data


def _read_env() -> dict[str, Any]:
    return {
        "api_base_url": os.getenv("GUI_AGENT_API_BASE_URL"),
        "api_key": os.getenv("GUI_AGENT_API_KEY"),
        "model": os.getenv("GUI_AGENT_MODEL"),
        "timeout": os.getenv("GUI_AGENT_TIMEOUT"),
        "max_rounds": os.getenv("GUI_AGENT_MAX_ROUNDS"),
        "temperature": os.getenv("GUI_AGENT_TEMPERATURE"),
        "monitor_id": os.getenv("GUI_AGENT_MONITOR_ID"),
        "enable_thinking": os.getenv("GUI_AGENT_ENABLE_THINKING"),
    }


def _to_bool_or_none(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"无效的布尔值: {value}")


def _pick(cli_value: Any, env_value: Any, file_value: Any, default: Any = None) -> Any:
    if cli_value is not None:
        return cli_value
    if env_value is not None:
        return env_value
    if file_value is not None:
        return file_value
    return default


def load_config(args: Any) -> AppConfig:
    file_cfg = _read_yaml(Path("config.yaml").resolve())
    env_cfg = _read_env()

    api_base_url = _pick(args.api_base_url, env_cfg["api_base_url"], file_cfg.get("api_base_url"), "https://api.openai.com/v1")
    api_key = _pick(args.api_key, env_cfg["api_key"], file_cfg.get("api_key"))
    model = _pick(args.model, env_cfg["model"], file_cfg.get("model"))

    timeout = float(_pick(args.timeout, env_cfg["timeout"], file_cfg.get("timeout"), 60))
    max_rounds = int(_pick(args.max_rounds, env_cfg["max_rounds"], file_cfg.get("max_rounds"), 8))
    temperature = float(_pick(args.temperature, env_cfg["temperature"], file_cfg.get("temperature"), 0.2))
    monitor_id = int(_pick(args.monitor_id, env_cfg["monitor_id"], file_cfg.get("monitor_id"), 1))
    enable_thinking = _to_bool_or_none(
        _pick(args.enable_thinking, env_cfg["enable_thinking"], file_cfg.get("enable_thinking"), True)
    )
    trust_env_proxy = _to_bool_or_none(
        _pick(
            args.trust_env_proxy,
            os.getenv("GUI_AGENT_TRUST_ENV_PROXY"),
            file_cfg.get("trust_env_proxy"),
            False,
        )
    )

    if not api_key:
        raise ValueError("缺少 API Key，请通过 CLI/ENV/配置文件提供")
    if not model:
        raise ValueError("缺少模型名称，请通过 CLI/ENV/配置文件提供")
    if max_rounds < 1:
        raise ValueError("max_rounds 必须 >= 1")
    if monitor_id < 1:
        raise ValueError("monitor_id 必须 >= 1")

    return AppConfig(
        api_base_url=api_base_url,
        api_key=api_key,
        model=model,
        timeout=timeout,
        max_rounds=max_rounds,
        temperature=temperature,
        monitor_id=monitor_id,
        enable_thinking=enable_thinking,
        trust_env_proxy=bool(trust_env_proxy),
    )
