"""Capture a monitor and recognize its chess position as FEN."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import chess
import mss
from PIL import Image


@dataclass(frozen=True)
class Detection:
    placement: str
    orientation: str
    confidence: float | None


def monitor_list() -> list[dict[str, int]]:
    """List physical monitors; returned rectangles use global screen coordinates."""
    with mss.mss() as capture:
        return [dict(item) for item in capture.monitors[1:]]


def _read_position(image: Image.Image) -> Detection:
    try:
        from chessimg2pos import predict_fen
    except ImportError as exc:
        raise RuntimeError(
            "Thiếu chessimg2pos. Hãy chạy setup_windows.bat hoặc pip install -r requirements.txt."
        ) from exc

    result: Any = predict_fen(image, output_type="full")
    if not isinstance(result, dict):
        raw = str(result)
        orientation = "unknown"
        confidence = None
    else:
        # "fen" is normalized to White's algebraic view; fen_as_drawn preserves
        # the image orientation. Square coordinates are calibrated as algebraic
        # names by the user, so the normalized FEN is the correct board state.
        raw = str(result.get("fen") or result.get("fen_as_drawn") or "")
        orientation = str(result.get("orientation") or "unknown").lower()
        raw_confidence = result.get("confidence")
        confidence = float(raw_confidence) if raw_confidence is not None else None

    if not raw.strip():
        raise ValueError("Không nhận diện được bàn cờ trong ảnh màn hình.")

    placement = raw.strip().split()[0]
    try:
        board = chess.Board(f"{placement} w - - 0 1")
    except ValueError as exc:
        raise ValueError(f"FEN từ ảnh không hợp lệ: {exc}") from exc

    if len(board.pieces(chess.KING, chess.WHITE)) != 1:
        raise ValueError("Ảnh nhận diện không có đúng một vua Trắng.")
    if len(board.pieces(chess.KING, chess.BLACK)) != 1:
        raise ValueError("Ảnh nhận diện không có đúng một vua Đen.")

    return Detection(
        placement=board.board_fen(),
        orientation=orientation,
        confidence=confidence,
    )


def capture_and_recognize(monitor_index: int) -> Detection:
    """Capture one physical monitor and convert the chessboard to a position."""
    with mss.mss() as capture:
        monitors = capture.monitors[1:]
        if not monitors:
            raise RuntimeError("Không tìm thấy màn hình vật lý.")
        if monitor_index < 0 or monitor_index >= len(monitors):
            raise IndexError("Màn hình được chọn không còn tồn tại.")

        shot = capture.grab(monitors[monitor_index])
        image = Image.frombytes("RGB", shot.size, shot.rgb)

    return _read_position(image)
