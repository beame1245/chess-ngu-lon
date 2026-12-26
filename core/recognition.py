"""Capture the calibrated screen region around a chessboard and recognize its pieces."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import chess
import mss
from PIL import Image

from core.board_region import infer_board_crop_box
from core.clock_detection import sample_clock_regions
from core.turn_detection import infer_side_to_move_from_last_move_highlight


@dataclass(frozen=True)
class Detection:
    placement: str
    orientation: str
    confidence: float | None
    crop_box: tuple[int, int, int, int]
    side_to_move: str | None = None
    last_move_squares: tuple[str, str] | None = None
    clock_samples: dict[str, bytes] | None = None


def monitor_list() -> list[dict[str, int]]:
    """List physical monitors; rectangles use global virtual-desktop coordinates."""
    with mss.mss() as capture:
        return [dict(item) for item in capture.monitors[1:]]


def _read_position(image: Image.Image) -> tuple[str, str, float | None]:
    try:
        from chessimg2pos import predict_fen
    except ImportError as exc:
        raise RuntimeError(
            "Thiếu chessimg2pos. Hãy chạy setup_windows.bat hoặc pip install -r requirements.txt."
        ) from exc

    # The reader accepts a PIL image. It returns the piece placement from
    # White's view, plus orientation/confidence metadata.
    result: Any = predict_fen(image, output_type="full")
    if not isinstance(result, dict):
        raw = str(result)
        orientation = "unknown"
        confidence = None
    else:
        raw = str(result.get("fen") or result.get("fen_as_drawn") or "")
        orientation = str(result.get("orientation") or "unknown").lower()
        raw_confidence = result.get("confidence")
        confidence = float(raw_confidence) if raw_confidence is not None else None

    if not raw.strip():
        raise ValueError("Không nhận diện được quân cờ trong vùng bàn cờ đã hiệu chỉnh.")

    placement = raw.strip().split()[0]
    try:
        board = chess.Board(f"{placement} w - - 0 1")
    except ValueError as exc:
        raise ValueError(f"Vị trí quân nhận diện được không hợp lệ: {exc}") from exc

    if len(board.pieces(chess.KING, chess.WHITE)) != 1:
        raise ValueError("Ảnh nhận diện không có đúng một vua Trắng.")
    if len(board.pieces(chess.KING, chess.BLACK)) != 1:
        raise ValueError("Ảnh nhận diện không có đúng một vua Đen.")

    return board.board_fen(), orientation, confidence


def capture_and_recognize(
    monitor_index: int,
    square_profiles: Mapping[str, Mapping[str, Sequence[int]]],
    clock_profiles: Mapping[str, Mapping[str, Sequence[int]]] | None = None,
) -> Detection:
    """Capture the calibrated board crop, recognize pieces, and inspect last-move highlights."""
    with mss.mss() as capture:
        monitors = capture.monitors[1:]
        if not monitors:
            raise RuntimeError("Không tìm thấy màn hình vật lý.")
        if monitor_index < 0 or monitor_index >= len(monitors):
            raise IndexError("Màn hình được chọn không còn tồn tại.")

        monitor = dict(monitors[monitor_index])
        shot = capture.grab(monitor)
        image = Image.frombytes("RGB", shot.size, shot.rgb)

    crop_centers = square_profiles.get("white") or square_profiles.get("black")
    if not crop_centers:
        raise ValueError("Chưa có bộ tọa độ bàn cờ để xác định vùng chụp.")

    crop_box = infer_board_crop_box(
        image.size,
        monitor,
        crop_centers,
        padding_fraction=0.14,
    )
    board_image = image.crop(crop_box)
    placement, orientation, confidence = _read_position(board_image)

    side_to_move: str | None = None
    last_move_squares: tuple[str, str] | None = None
    clock_samples: dict[str, bytes] = {}
    if clock_profiles is not None:
        clock_regions = clock_profiles.get(orientation, {})
        clock_samples = sample_clock_regions(image, monitor, clock_regions)

    active_centers = square_profiles.get(orientation)
    if active_centers:
        inferred_turn, last_move_squares = infer_side_to_move_from_last_move_highlight(
            image,
            monitor,
            active_centers,
            placement,
        )
        if inferred_turn is not None:
            side_to_move = "w" if inferred_turn == chess.WHITE else "b"

    return Detection(
        placement=placement,
        orientation=orientation,
        confidence=confidence,
        crop_box=crop_box,
        side_to_move=side_to_move,
        last_move_squares=last_move_squares,
        clock_samples=clock_samples,
    )
