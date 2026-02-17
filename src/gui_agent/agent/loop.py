"""Core agent loop — orchestrates model ↔ tool interaction.

Uses the OpenAI Chat Completions API with native tool calling support.
The model's tool calls are represented via ``tool_calls`` in the assistant
message, and results are sent back as ``role: "tool"`` messages with
matching ``tool_call_id``.

Screenshots are sent as ``image_url`` content blocks in user messages,
using the standard ``{"url": "data:image/jpeg;base64,..."}`` format.
To keep the request body under 6 MB, only the most recent screenshot is
kept in its full base64 form; older screenshots are replaced with a
text placeholder.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from gui_agent.agent.prompts import SYSTEM_PROMPT, TOOLS
from gui_agent.agent.state import AgentState
from gui_agent.config import AppConfig
from gui_agent.llm.client import LLMClient
from gui_agent.tools.desktop import mouse_click
from gui_agent.tools.screenshot import capture_monitor, setup_dpi_awareness


# ── helpers ───────────────────────────────────────────────────────────────


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _dump_response(response: Any) -> str:
    """Pretty-print a ChatCompletion response, truncating base64 blobs."""

    def _sanitize(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: _sanitize(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_sanitize(v) for v in obj]
        if isinstance(obj, str):
            if obj.startswith("data:image/"):
                return f"{obj[:60]}…<base64_omitted>"
            if len(obj) > 800:
                return f"{obj[:300]}…<{len(obj) - 300} chars omitted>"
        return obj

    if hasattr(response, "model_dump"):
        try:
            return json.dumps(_sanitize(response.model_dump()),
                              ensure_ascii=False, indent=2, default=str)
        except Exception:
            pass
    return str(response)


def _print_chat_style(response: Any, round_idx: int) -> None:
    """Print a human-friendly summary of the model response (chat-app style)."""
    choice = response.choices[0]
    msg = choice.message

    # Header — single print call to prevent interleaving
    header = (
        f"\n{'─' * 40}\n"
        f"  轮次 {round_idx}\n"
        f"{'─' * 40}"
    )
    print(header, flush=True)

    # ── thinking / reasoning ──
    thinking = getattr(msg, "reasoning_content", None) or ""
    if not thinking:
        # Some models put thinking in a different field
        thinking = getattr(msg, "thinking", None) or ""
    if thinking:
        lines = thinking.strip().splitlines()
        print(f"\n💭 思考：", flush=True)
        for line in lines:
            print(f"   {line}")

    # ── text content ──
    text = (msg.content or "").strip()
    if text:
        print(f"\n💬 回复：{text}", flush=True)

    # ── tool calls ──
    if msg.tool_calls:
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            if name == "capture_screenshot":
                print(f"\n📸 截取屏幕截图...", flush=True)
            elif name == "mouse_click":
                x = args.get("x", "?")
                y = args.get("y", "?")
                btn = args.get("button", "left")
                ct = args.get("click_type", "single")
                action = "双击" if ct == "double" else "单击"
                side = "右键" if btn == "right" else ""
                print(f"\n🖱️  {side}{action} ({x}, {y})", flush=True)
            elif name == "finish_task":
                success = args.get("success", True)
                message = args.get("message", "")
                icon = "✅" if success else "❌"
                print(f"\n{icon} 任务结束：{message}", flush=True)
            else:
                print(f"\n🔧 调用 {name}({json.dumps(args, ensure_ascii=False)})", flush=True)

    print(flush=True)


def _evict_old_screenshots(messages: list[dict[str, Any]], keep: int = 1) -> None:
    """Replace base64 image data in older messages with a text placeholder.

    Scans ``messages`` in reverse and keeps only the *keep* most recent
    image blocks intact.  Earlier ones are replaced with a text description
    so the model still knows a screenshot was taken, but the payload stays
    small.
    """
    found = 0
    for msg in reversed(messages):
        if msg.get("role") != "user":
            continue
        content = msg.get("content")
        if not isinstance(content, list):
            continue
        for i, block in enumerate(content):
            if not isinstance(block, dict):
                continue
            if block.get("type") != "image_url":
                continue
            found += 1
            if found > keep:
                content[i] = {
                    "type": "text",
                    "text": "[历史截图已省略以节省传输体积]",
                }


# ── main loop ─────────────────────────────────────────────────────────────


def run_agent_loop(
    task: str,
    config: AppConfig,
    logger: logging.Logger,
    *,
    debug: bool = False,
) -> AgentState:
    """Run the GUI agent until the task is done or max rounds reached."""

    # 0. ensure DPI awareness before anything else
    setup_dpi_awareness()

    state = AgentState()
    client = LLMClient(
        api_base_url=config.api_base_url,
        api_key=config.api_key,
        timeout=config.timeout,
        trust_env_proxy=config.trust_env_proxy,
    )

    # ── conversation history (Chat Completions native format) ─────
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"请完成以下任务：{task}"},
    ]

    # Frame of the last screenshot (for coordinate mapping)
    last_frame: dict[str, int] | None = None
    no_tool_rounds = 0

    for round_idx in range(1, config.max_rounds + 1):
        state.rounds = round_idx
        logger.info("── 轮次 %d ──", round_idx)

        # ── evict old screenshots to keep payload small ───────────
        _evict_old_screenshots(messages, keep=1)

        # ── call model ────────────────────────────────────────────
        try:
            response = client.create_chat_completion(
                model=config.model,
                messages=messages,
                tools=TOOLS,
                temperature=config.temperature,
                enable_thinking=config.enable_thinking,
            )
        except Exception as ex:
            logger.error("模型调用失败: %s", ex)
            state.done = True
            state.stop_reason = "model_response_failed"
            state.final_answer = f"模型调用失败: {ex}"
            break

        # ── display response ───────────────────────────────────────
        if debug:
            print(f"\n===== 模型响应 (轮次 {round_idx}) =====")
            print(_dump_response(response))
            print("=" * 48)
        else:
            _print_chat_style(response, round_idx)

        # ── extract message from response ─────────────────────────
        choice = response.choices[0]
        finish_reason = choice.finish_reason
        assistant_msg = choice.message

        # ── check for tool calls ──────────────────────────────────
        tool_calls = assistant_msg.tool_calls

        if not tool_calls:
            no_tool_rounds += 1
            text = (assistant_msg.content or "").strip()
            if text:
                state.final_answer = text

            # Record assistant message in history
            messages.append({"role": "assistant", "content": text or ""})

            logger.warning("轮次 %d 无工具调用, text=%s", round_idx,
                           text[:200] if text else "<empty>")
            if no_tool_rounds >= 2:
                state.done = True
                state.stop_reason = "model_text_without_tool"
                break
            # Nudge the model to use tools
            messages.append({
                "role": "user",
                "content": f"请继续操作。当前任务：{task}",
            })
            continue

        no_tool_rounds = 0

        # ── record assistant message (with tool_calls) in history ─
        # We must preserve the tool_calls structure for the API to
        # correctly match subsequent tool result messages.
        assistant_dict: dict[str, Any] = {
            "role": "assistant",
            "content": assistant_msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in tool_calls
            ],
        }
        messages.append(assistant_dict)

        # ── process each tool call ────────────────────────────────
        screenshot_image_url: str | None = None

        for tc in tool_calls:
            name: str = tc.function.name
            try:
                args: dict = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            tool_result: str = ""

            # ─── capture_screenshot ───────────────────────────────
            if name == "capture_screenshot":
                try:
                    cap = capture_monitor(config.monitor_id)
                    state.screenshots_taken += 1
                    last_frame = {
                        "left": cap.left,
                        "top": cap.top,
                        "width": cap.width,
                        "height": cap.height,
                    }
                    meta = {
                        "ok": True,
                        "width": cap.width,
                        "height": cap.height,
                    }
                    screenshot_image_url = cap.data_url
                except Exception as ex:
                    meta = {"ok": False, "error": str(ex)}

                tool_result = json.dumps(meta, ensure_ascii=False)
                if not debug:
                    if meta.get("ok"):
                        print(f"   → 截图成功 {meta['width']}×{meta['height']}", flush=True)
                    else:
                        print(f"   → 截图失败: {meta.get('error', '未知错误')}", flush=True)
                logger.info("[tool] capture_screenshot → %dx%d",
                            cap.width if cap else 0, cap.height if cap else 0)

            # ─── mouse_click ──────────────────────────────────────
            elif name == "mouse_click":
                raw_x = _safe_int(args.get("x", 0))
                raw_y = _safe_int(args.get("y", 0))

                abs_x, abs_y = _to_absolute(raw_x, raw_y, last_frame)

                btn = str(args.get("button", "left"))
                ct = str(args.get("click_type", "single"))
                result = mouse_click(x=abs_x, y=abs_y, button=btn, click_type=ct)

                tool_result = json.dumps(result, ensure_ascii=False)
                if not debug:
                    status = "ok" if result["ok"] else result.get("detail", "失败")
                    print(f"   → norm({raw_x},{raw_y}) → pixel({abs_x},{abs_y}) {status}", flush=True)
                logger.info("[tool] mouse_click norm(%d,%d)→pixel(%d,%d) %s %s → %s",
                            raw_x, raw_y, abs_x, abs_y, btn, ct,
                            "ok" if result["ok"] else result["detail"])

            # ─── finish_task ──────────────────────────────────────
            elif name == "finish_task":
                success = args.get("success", True)
                msg = args.get("message", "任务结束")
                state.done = True
                state.stop_reason = "model_done_signal"
                state.final_answer = msg

                tool_result = json.dumps(
                    {"ok": True, "success": success, "message": msg},
                    ensure_ascii=False,
                )
                logger.info("[tool] finish_task success=%s msg=%s", success, msg)

            # ─── unknown tool ─────────────────────────────────────
            else:
                tool_result = f"未知工具 {name}，请使用已定义的工具。"

            # ── send tool result back as role="tool" ──────────────
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": tool_result,
            })

        # ── append screenshot as a user message with image_url ────
        if screenshot_image_url:
            messages.append({
                "role": "user",
                "content": [
                    {"type": "text", "text": "以上工具已执行完毕，当前屏幕截图如下："},
                    {
                        "type": "image_url",
                        "image_url": {"url": screenshot_image_url},
                    },
                ],
            })

        if state.done:
            break

    # ── epilogue ──────────────────────────────────────────────────────
    if not state.done:
        state.stop_reason = "max_rounds_reached"
        if not state.final_answer:
            state.final_answer = "已达最大轮次，任务未完成。"

    return state


# ── coordinate mapping ────────────────────────────────────────────────────

# The model returns normalised coordinates in [0, 999].
_COORD_SCALE = 1000


def _to_absolute(x: int, y: int, frame: dict[str, int] | None) -> tuple[int, int]:
    """Convert normalised [0, 999] coordinates to absolute screen coords.

    The model outputs coordinates in a 1000-based normalised space so that
    results are independent of the internal image resolution used by the
    vision encoder.  We map them back to physical pixels here:

        pixel_x = norm_x / 1000 * width  + left_offset
        pixel_y = norm_y / 1000 * height + top_offset
    """
    if not frame:
        return x, y

    left = frame.get("left", 0)
    top = frame.get("top", 0)
    w = max(1, frame.get("width", 1))
    h = max(1, frame.get("height", 1))

    # Clamp normalised input to [0, 999]
    nx = max(0, min(_COORD_SCALE - 1, x))
    ny = max(0, min(_COORD_SCALE - 1, y))

    # Map to pixel space
    px = int(nx / _COORD_SCALE * w)
    py = int(ny / _COORD_SCALE * h)

    # Clamp to image bounds then add monitor offset
    px = max(0, min(w - 1, px))
    py = max(0, min(h - 1, py))
    return left + px, top + py
