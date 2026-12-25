"""Execute a chess move as two separate clicks: source square, then destination."""

from __future__ import annotations

import time
from typing import Mapping, Sequence

import chess
from pynput.mouse import Button, Controller


def click_move(
    move: chess.Move,
    square_centers: Mapping[str, Sequence[int]],
    pause_seconds: float = 0.18,
) -> None:
    """Click the source square and then the destination square; never drag."""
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

    mouse = Controller()

    # Click 1: select the piece on the source square.
    mouse.position = (x1, y1)
    time.sleep(0.04)
    mouse.click(Button.left, 1)

    # Click 2: select the destination square. This deliberately is not a drag.
    time.sleep(max(0.08, float(pause_seconds)))
    mouse.position = (x2, y2)
    time.sleep(0.04)
    mouse.click(Button.left, 1)
