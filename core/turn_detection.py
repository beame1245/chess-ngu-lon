"""Infer side to move from last-move highlights without sampling piece artwork."""

from __future__ import annotations

from statistics import median
from typing import Mapping, Sequence

import chess
import numpy as np
from PIL import Image


def _square_pitch(centers: Mapping[str, Sequence[int]]) -> float:
    pitches: list[float] = []
    for file_name in "abcdefgh":
        for rank in "12345678":
            x, y = map(float, centers[f"{file_name}{rank}"])
            if file_name != "h":
                nx, ny = map(float, centers[f"{chr(ord(file_name) + 1)}{rank}"])
                pitches.append(float(np.hypot(nx - x, ny - y)))
            if rank != "8":
                nx, ny = map(float, centers[f"{file_name}{int(rank) + 1}"])
                pitches.append(float(np.hypot(nx - x, ny - y)))
    if not pitches:
        raise ValueError("Không tính được kích thước ô từ 64 tọa độ.")
    return float(median(pitches))


def _patch_median(
    image: np.ndarray,
    cx: float,
    cy: float,
    radius: int,
) -> np.ndarray | None:
    x1 = int(round(cx)) - radius
    x2 = int(round(cx)) + radius + 1
    y1 = int(round(cy)) - radius
    y2 = int(round(cy)) + radius + 1
    if x1 < 0 or y1 < 0 or x2 > image.shape[1] or y2 > image.shape[0]:
        return None
    patch = image[y1:y2, x1:x2, :3]
    if patch.size == 0:
        return None
    return np.median(patch.reshape(-1, 3), axis=0)


def _background_colour(
    image: np.ndarray,
    center_x: float,
    center_y: float,
    pitch: float,
) -> np.ndarray | None:
    """Sample four inner corners, away from the centre where chess pieces sit."""
    offset = pitch * 0.39
    radius = max(2, int(round(pitch * 0.028)))
    patches = [
        _patch_median(
            image,
            center_x + sx * offset,
            center_y + sy * offset,
            radius,
        )
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1))
    ]
    valid = [patch for patch in patches if patch is not None]
    if len(valid) < 3:
        return None
    return np.median(np.stack(valid), axis=0)


def infer_side_to_move_from_last_move_highlight(
    screenshot: Image.Image,
    monitor: Mapping[str, int],
    square_centers: Mapping[str, Sequence[int]],
    placement: str,
    *,
    color_distance_threshold: float = 34.0,
    ambiguity_margin: float = 12.0,
) -> tuple[chess.Color | None, tuple[str, str] | None]:
    """Return (side-to-move, (source, destination)) from two highlighted squares.

    The background model is learned only from empty squares. Samples are taken
    near the four corners of each square so that piece artwork, move dots, and
    selection glyphs at the centre do not contaminate the colour measurement.

    The last-move source must now be empty, while the destination contains the
    piece that just moved. The side to move is opposite that piece's colour.
    Ambiguous or absent highlights return None rather than guessing.
    """
    required = {
        f"{file_name}{rank}"
        for file_name in "abcdefgh"
        for rank in "12345678"
    }
    if not required.issubset(square_centers):
        return None, None

    try:
        board = chess.Board(f"{placement} w - - 0 1")
    except ValueError:
        return None, None

    rgb = np.asarray(screenshot.convert("RGB"), dtype=np.uint8)
    left = int(monitor.get("left", 0))
    top = int(monitor.get("top", 0))
    pitch = _square_pitch(square_centers)

    colours: dict[str, np.ndarray] = {}
    empty_by_parity: dict[int, list[np.ndarray]] = {0: [], 1: []}

    for file_index, file_name in enumerate("abcdefgh"):
        for rank in "12345678":
            square = f"{file_name}{rank}"
            gx, gy = map(float, square_centers[square])
            colour = _background_colour(
                rgb,
                gx - left,
                gy - top,
                pitch,
            )
            if colour is None:
                continue
            colours[square] = colour

            # Use only empty squares to build the board's two normal square
            # colours. Occupied squares are never allowed to set the baseline.
            if board.piece_at(chess.parse_square(square)) is None:
                parity = (file_index + int(rank) - 1) % 2
                empty_by_parity[parity].append(colour)

    if len(colours) < 60 or any(len(samples) < 3 for samples in empty_by_parity.values()):
        return None, None

    baselines = {
        parity: np.median(np.stack(samples), axis=0)
        for parity, samples in empty_by_parity.items()
    }

    empty_candidates: list[tuple[str, float]] = []
    occupied_candidates: list[tuple[str, float]] = []

    for file_index, file_name in enumerate("abcdefgh"):
        for rank in "12345678":
            square = f"{file_name}{rank}"
            colour = colours.get(square)
            if colour is None:
                continue
            parity = (file_index + int(rank) - 1) % 2
            distance = float(np.linalg.norm(colour - baselines[parity]))
            if distance < color_distance_threshold:
                continue
            if board.piece_at(chess.parse_square(square)) is None:
                empty_candidates.append((square, distance))
            else:
                occupied_candidates.append((square, distance))

    # There must be one clear empty highlighted source and one clear occupied
    # highlighted destination. Extra noisy anomalies are ranked, but a close
    # runner-up makes the result ambiguous and is rejected.
    empty_candidates.sort(key=lambda item: item[1], reverse=True)
    occupied_candidates.sort(key=lambda item: item[1], reverse=True)
    if not empty_candidates or not occupied_candidates:
        return None, None

    source, source_score = empty_candidates[0]
    destination, destination_score = occupied_candidates[0]

    if len(empty_candidates) > 1:
        if source_score - empty_candidates[1][1] < ambiguity_margin:
            return None, None
    if len(occupied_candidates) > 1:
        if destination_score - occupied_candidates[1][1] < ambiguity_margin:
            return None, None

    moving_piece = board.piece_at(chess.parse_square(destination))
    if moving_piece is None:
        return None, None

    # Last move's source and destination must be on a legal movement line for
    # the piece on the destination square. This rejects unrelated highlighted
    # squares in the common case without relying on a platform-specific theme.
    from_square = chess.parse_square(source)
    to_square = chess.parse_square(destination)
    dx = abs(chess.square_file(to_square) - chess.square_file(from_square))
    dy = abs(chess.square_rank(to_square) - chess.square_rank(from_square))
    piece_type = moving_piece.piece_type

    plausible = {
        chess.PAWN: (dx <= 1 and 1 <= dy <= 2),
        chess.KNIGHT: (dx, dy) in ((1, 2), (2, 1)),
        chess.BISHOP: (dx == dy and dx > 0),
        chess.ROOK: ((dx == 0) != (dy == 0)),
        chess.QUEEN: ((dx == dy and dx > 0) or ((dx == 0) != (dy == 0))),
        chess.KING: (max(dx, dy) == 1 or (dx == 0 and dy == 2)),
    }.get(piece_type, False)
    if not plausible:
        return None, None

    # The destination piece is the side that just moved, not the side to move.
    return not moving_piece.color, (source, destination)
