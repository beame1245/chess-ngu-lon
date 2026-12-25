"""Execute ordinary moves with two clicks and promotions with a third selector click."""

from __future__ import annotations

import threading
import time
from typing import Mapping, Sequence

import chess
from pynput.mouse import Button, Controller

PROMOTION_SUFFIX = {
    chess.QUEEN: "q",
    chess.ROOK: "r",
    chess.BISHOP: "b",
    chess.KNIGHT: "n",
}


def promotion_coordinate_key(move: chess.Move) -> str:
    """Return an independent coordinate key such as 'c_n' when a pawn promotes on c8 or c1."""
    if move.promotion not in PROMOTION_SUFFIX:
        raise ValueError("Loại phong cấp không hợp lệ.")
    destination_file = chess.square_name(move.to_square)[0]
    return f"{destination_file}_{PROMOTION_SUFFIX[move.promotion]}"


def click_move(
    move: chess.Move,
    square_centers: Mapping[str, Sequence[int]],
    promotion_centers: Mapping[str, Sequence[int]] | None = None,
    pause_seconds: float = 0.18,
    promotion_pause_seconds: float = 0.35,
    cancel_event: threading.Event | None = None,
) -> None:
    """Click source and destination; a promotion adds a third click on its piece selector."""
    source = chess.square_name(move.from_square)
    destination = chess.square_name(move.to_square)

    if source not in square_centers or destination not in square_centers:
        raise ValueError(f"Chưa hiệu chỉnh tọa độ cho {source} hoặc {destination}.")

    source_point = tuple(map(int, square_centers[source]))
    destination_point = tuple(map(int, square_centers[destination]))
    if source_point == destination_point:
        raise ValueError("Tọa độ ô nguồn và ô đích đang trùng nhau.")

    promotion_point: tuple[int, int] | None = None
    if move.promotion is not None:
        key = promotion_coordinate_key(move)
        if promotion_centers is None or key not in promotion_centers:
            raise ValueError(
                f"Chưa hiệu chỉnh tọa độ phong cấp riêng tại ô cuối {key[0]} "
                f"→ {PROMOTION_SUFFIX[move.promotion].upper()}. "
                "Hãy hiệu chỉnh đúng mục này trước khi chạy."
            )
        promotion_point = tuple(map(int, promotion_centers[key]))

    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Đã dừng trước khi click.")

    mouse = Controller()

    def wait_or_cancel(seconds: float, message: str) -> None:
        delay = max(0.04, float(seconds))
        if cancel_event is not None:
            if cancel_event.wait(delay):
                raise InterruptedError(message)
        else:
            time.sleep(delay)

    def click(point: tuple[int, int], wait_before: float = 0.04) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Đã dừng trước khi click tiếp theo.")
        mouse.position = point
        time.sleep(wait_before)
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Đã dừng trước khi click tiếp theo.")
        mouse.click(Button.left, 1)

    # Click 1: select the pawn/piece at the source square.
    click(source_point)
    wait_or_cancel(
        pause_seconds,
        "Đã dừng sau click ô nguồn; ô đích chưa được click.",
    )

    # Click 2: move it to the destination square.
    click(destination_point)

    if promotion_point is not None:
        # The chess site shows its promotion selector after the destination click.
        wait_or_cancel(
            promotion_pause_seconds,
            "Đã dừng sau click ô đích; chưa chọn quân phong cấp.",
        )
        # Click 3: choose this destination-file + piece-type's individually calibrated point.
        click(promotion_point, wait_before=0.03)
