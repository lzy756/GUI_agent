"""Windows mouse click utilities (DPI-aware)."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys
import time

# Win32 mouse_event flags
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_RIGHTDOWN = 0x0008
_MOUSEEVENTF_RIGHTUP = 0x0010


def _click_once(down_flag: int, up_flag: int) -> None:
    ctypes.windll.user32.mouse_event(down_flag, 0, 0, 0, 0)
    ctypes.windll.user32.mouse_event(up_flag, 0, 0, 0, 0)


def mouse_click(
    x: int,
    y: int,
    button: str = "left",
    click_type: str = "single",
) -> dict:
    """Move cursor to (*x*, *y*) and perform a click.

    Parameters
    ----------
    x, y : int
        Physical-pixel screen coordinates (matching DPI-aware capture).
    button : str
        ``"left"`` or ``"right"``.
    click_type : str
        ``"single"`` or ``"double"``.

    Returns
    -------
    dict with ``ok``, ``x``, ``y``, ``button``, ``click_type``, ``detail``.
    """
    if sys.platform != "win32":
        return {"ok": False, "x": x, "y": y, "button": button,
                "click_type": click_type, "detail": "仅支持 Windows"}

    button = button.strip().lower()
    if button not in {"left", "right"}:
        return {"ok": False, "x": x, "y": y, "button": button,
                "click_type": click_type, "detail": "button 必须是 left 或 right"}

    click_type = click_type.strip().lower()
    if click_type not in {"single", "double"}:
        click_type = "single"

    try:
        ctypes.windll.user32.SetCursorPos(int(x), int(y))
        time.sleep(0.03)

        if button == "left":
            _click_once(_MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP)
            if click_type == "double":
                time.sleep(0.08)
                _click_once(_MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP)
        else:
            _click_once(_MOUSEEVENTF_RIGHTDOWN, _MOUSEEVENTF_RIGHTUP)
    except Exception as ex:
        return {"ok": False, "x": x, "y": y, "button": button,
                "click_type": click_type, "detail": str(ex)}

    # Read back actual cursor position for verification
    pt = ctypes.wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))

    action_label = {
        ("left", "single"): "左键单击",
        ("left", "double"): "左键双击",
        ("right", "single"): "右键单击",
    }.get((button, click_type), f"{button} {click_type}")

    return {
        "ok": True,
        "x": pt.x,
        "y": pt.y,
        "button": button,
        "click_type": click_type,
        "detail": f"{action_label} 已执行于 ({pt.x}, {pt.y})",
    }
