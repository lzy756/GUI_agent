"""DPI-aware screen capture utilities for Windows."""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes
import io
import sys
from dataclasses import dataclass
from datetime import datetime, timezone

import mss
from PIL import Image

# ---------------------------------------------------------------------------
# DPI awareness — must be called once before any screen-coordinate work.
# ---------------------------------------------------------------------------

_dpi_aware_set = False


def setup_dpi_awareness() -> None:
    """Declare per-monitor DPI awareness so coordinates are in physical pixels."""
    global _dpi_aware_set
    if _dpi_aware_set or sys.platform != "win32":
        return
    try:
        # Per-Monitor DPI Aware v2 (Windows 10 1703+)
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            # Fallback: System DPI Aware
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    _dpi_aware_set = True


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class CapturedImage:
    """Screenshot result with coordinate metadata."""

    monitor_id: int
    left: int           # monitor X offset in virtual desktop (physical px)
    top: int            # monitor Y offset in virtual desktop (physical px)
    width: int          # screenshot width  (physical px)
    height: int         # screenshot height (physical px)
    captured_at: str
    image_base64: str

    @property
    def data_url(self) -> str:
        return f"data:image/jpeg;base64,{self.image_base64}"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def list_monitors() -> list[dict]:
    """Return metadata for each physical monitor."""
    setup_dpi_awareness()
    with mss.mss() as sct:
        result: list[dict] = []
        for idx in range(1, len(sct.monitors)):
            mon = sct.monitors[idx]
            result.append(
                {
                    "monitor_id": idx,
                    "left": mon["left"],
                    "top": mon["top"],
                    "width": mon["width"],
                    "height": mon["height"],
                }
            )
    return result


def capture_monitor(monitor_id: int) -> CapturedImage:
    """Capture a full screenshot of the specified monitor.

    After ``setup_dpi_awareness()`` the coordinates returned by MSS and by
    ``SetCursorPos`` share the same physical-pixel coordinate space, so
    the model's pixel coordinates can be used directly.

    The screenshot is compressed to JPEG (quality=90) to significantly
    reduce the base64 payload size (~80-90% smaller than PNG).
    """
    setup_dpi_awareness()
    with mss.mss() as sct:
        max_id = len(sct.monitors) - 1
        if monitor_id < 1 or monitor_id > max_id:
            raise ValueError(f"monitor_id 无效: {monitor_id}，可用范围 1..{max_id}")

        mon = sct.monitors[monitor_id]
        shot = sct.grab(mon)

        # shot.size gives the actual captured pixel dimensions
        img_w, img_h = shot.size

        # Convert MSS raw BGRA data to a Pillow Image, then compress as JPEG
        pil_img = Image.frombytes("RGB", shot.size, shot.rgb)
        buf = io.BytesIO()
        pil_img.save(buf, format="JPEG", quality=90)
        jpeg_bytes = buf.getvalue()
        img_b64 = base64.b64encode(jpeg_bytes).decode("utf-8")

        captured_at = datetime.now(timezone.utc).isoformat()

        return CapturedImage(
            monitor_id=monitor_id,
            left=mon["left"],
            top=mon["top"],
            width=img_w,
            height=img_h,
            captured_at=captured_at,
            image_base64=img_b64,
        )
