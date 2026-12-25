"""Execute a chess move as two separate clicks: source square, then destination."""

from __future__ import annotations

import threading
import time
from typing import Mapping, Sequence

import chess
from pynput.mouse import Button, Controller


def click_move(
    move: chess.Move,
    square_centers: Mapping[str, Sequence[int]],
    pause_seconds: float = 0.18,
    cancel_event: threading.Event | None = None,
) -> None:
    """Click source, pause, click destination. Never holds the button or drags."""
    if move.promotion is not None:
        raise NotImplementedError(
            "Nước phong cấp cần chọn quân trong menu của bàn cờ; thao tác này cần làm thủ công."
        )

    source = chess.square_name(move.from_square)
    destination = chess.square_name(move.to_square)
    if source not in square_centers or destination not in square_centers:
        raise ValueError(f"Chưa hiệu chỉnh tọa độ cho {source} hoặc {destination}.")

    x1, y1 = map(int, square_centers[source])
    x2, y2 = map(int, square_centers[destination])
    if (x1, y1) == (x2, y2):
        raise ValueError("Tọa độ ô nguồn và ô đích đang trùng nhau.")

    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Đã dừng trước khi click.")

    mouse = Controller()

    # Click 1: select the source square.
    mouse.position = (x1, y1)
    time.sleep(0.04)
    mouse.click(Button.left, 1)

    # The wait is interruptible so stopping the app won't send a late
    # destination click after the user has pressed Tab.
    pause = max(0.08, float(pause_seconds))
    if cancel_event is not None:
        if cancel_event.wait(pause):
            raise InterruptedError("Đã dừng sau click ô nguồn; ô đích chưa được click.")
    else:
        time.sleep(pause)

    # Click 2: select the destination square.
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Đã dừng trước click ô đích.")
    mouse.position = (x2, y2)
    time.sleep(0.04)
    mouse.click(Button.left, 1)
