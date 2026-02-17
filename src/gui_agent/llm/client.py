"""Thin wrapper around the OpenAI SDK for DashScope Chat Completions API."""

from __future__ import annotations

import logging
import time
from typing import Any, cast

import httpx
from openai import APIConnectionError, APIStatusError, OpenAI, RateLimitError

logger = logging.getLogger(__name__)


class LLMClient:
    """Client for DashScope's OpenAI-compatible Chat Completions API."""

    def __init__(
        self,
        api_base_url: str,
        api_key: str,
        timeout: float = 60.0,
        trust_env_proxy: bool = False,
    ) -> None:
        self._http = httpx.Client(timeout=timeout, trust_env=trust_env_proxy)
        self._client = OpenAI(
            base_url=api_base_url,
            api_key=api_key,
            timeout=timeout,
            http_client=self._http,
        )

    # ------------------------------------------------------------------
    # Main request method
    # ------------------------------------------------------------------

    def create_chat_completion(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        temperature: float,
        tool_choice: str | dict[str, Any] | None = None,
        enable_thinking: bool | None = None,
        max_retries: int = 2,
    ) -> Any:
        """Send a Chat Completions API request with automatic retry on transient errors."""

        payload: dict[str, Any] = {
            "model": model,
            "messages": cast(Any, messages),
            "tools": cast(Any, tools),
            "temperature": temperature,
        }

        if tool_choice is not None:
            payload["tool_choice"] = tool_choice

        if enable_thinking is not None:
            payload["extra_body"] = {"enable_thinking": enable_thinking}

        last_error: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                return self._client.chat.completions.create(**cast(Any, payload))
            except RateLimitError as ex:
                last_error = ex
                if attempt >= max_retries:
                    break
                wait = 2.0 * (attempt + 1)
                logger.warning("Rate-limited (attempt %d), retrying in %.1fs…", attempt + 1, wait)
                time.sleep(wait)
            except (APIConnectionError, APIStatusError) as ex:
                last_error = ex
                if attempt >= max_retries:
                    break
                wait = 1.0 * (attempt + 1)
                logger.warning("API error (attempt %d): %s, retrying…", attempt + 1, ex)
                time.sleep(wait)

        raise RuntimeError(f"DashScope API 调用失败: {last_error}")
