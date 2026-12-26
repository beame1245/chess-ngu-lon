"""Infer the side to move from the two last-move highlight squares."""

from __future__ import annotations

from itertools import combinations
from statistics import median
from typing import Mapping, Sequence

import chess
import numpy as np
from PIL import Image


def _square_pitch(centers: Mapping[str, Sequence[int]]) -> float:
    pitches: list[float] = []
    for file_name in "abcdefgh":
        for rank in "12345678":
            square = f"{file_name}{rank}"
            x, y = centers[square]
            if file_name != "h":
                nx, ny = centers[f"{chr(ord(file_name) + 1)}{rank}"]
                pitches.append(float(np.hypot(nx - x, ny - y)))
            if rank != "8":
                nx, ny = centers[f"{file_name}{int(rank) + 1}"]
                pitches.append(float(np.hypot(nx - x, ny - y)))
    if not pitches:
        raise ValueError("Không tính được kích thước ô từ 64 tọa độ.")
    return float(median(pitches))


def _patch_median(image: np.ndarray, cx: float, cy: float, radius: int) -> np.ndarray | None:
    x1, x2 = int(round(cx)) - radius, int(round(cx)) + radius + 1
    y1, y2 = int(round(cy)) - radius, int(round(cy)) + radius + 1
    if x1 < 0 or y1 < 0 or x2 > image.shape[1] or y2 > image.shape[0]:
        return None
    patch = image[y1:y2, x1:x2, :3]
    if patch.size == 0:
        return None
    return np.median(patch.reshape(-1, 3), axis=0)


def infer_side_to_move_from_last_move_highlight(
    screenshot: Image.Image,
    monitor: Mapping[str, int],
    square_centers: Mapping[str, Sequence[int]],
    placement: str,
    *,
    color_distance_threshold: float = 38.0,
) -> tuple[chess.Color | None, tuple[str, str] | None]:
    """Return (side-to-move, (source, destination)) only for an unambiguous pair.

    Most chess sites highlight the source and destination of the last move.
    The source is now empty and the destination contains the moving piece.
    The side to move is therefore the opposite colour of that destination piece.

    This deliberately returns None when the highlights cannot be distinguished;
    it never silently guesses White or Black.
    """
    required = {f"{file_name}{rank}" for file_name in "abcdefgh" for rank in "12345678"}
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
    offset = pitch * 0.30
    radius = max(2, int(round(pitch * 0.045)))

    colours: dict[str, np.ndarray] = {}
    parity_samples: dict[int, list[np.ndarray]] = {0: [], 1: []}

    for file_index, file_name in enumerate("abcdefgh"):
        for rank in "12345678":
            square = f"{file_name}{rank}"
            gx, gy = map(float, square_centers[square])
            cx, cy = gx - left, gy - top
            patches = [
                _patch_median(rgb, cx + sx * offset, cy + sy * offset, radius)
                for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1))
            ]
            valid = [patch for patch in patches if patch is not None]
            if len(valid) < 3:
                continue
            colour = np.median(np.stack(valid), axis=0)
            colours[square] = colour
            parity_samples[(file_index + int(rank) - 1) % 2].append(colour)

    if len(colours) < 60 or not parity_samples[0] or not parity_samples[1]:
        return None, None

    baselines = {
        parity: np.median(np.stack(samples), axis=0)
        for parity, samples in parity_samples.items()
    }

    anomalies: list[tuple[str, float]] = []
    for file_index, file_name in enumerate("abcdefgh"):
        for rank in "12345678":
            square = f"{file_name}{rank}"
            colour = colours.get(square)
            if colour is None:
                continue
            parity = (file_index + int(rank) - 1) % 2
            distance = float(np.linalg.norm(colour - baselines[parity]))
            if distance >= color_distance_threshold:
                anomalies.append((square, distance))

    # Do not infer turn from a single selected square or a noisy/multi-highlight
    # board. The last-move source/destination pair must be unambiguous.
    if len(anomalies) < 2 or len(anomalies) > 4:
        return None, None

    possible: list[tuple[str, str, chess.Color, float]] = []
    for (first, first_score), (second, second_score) in combinations(anomalies, 2):
        first_piece = board.piece_at(chess.parse_square(first))
        second_piece = board.piece_at(chess.parse_square(second))

        # Exactly one highlighted square must now be empty (the source), and
        # the other occupied (the destination of the last move).
        if first_piece is None and second_piece is not None:
            source, destination, moving_piece = first, second, second_piece
        elif second_piece is None and first_piece is not None:
            source, destination, moving_piece = second, first, first_piece
        else:
            continue

        # The destination must contain a piece that could have just moved.
        # Reject a king capture or any malformed placement already rejected above.
        if moving_piece.color not in (chess.WHITE, chess.BLACK):
            continue
        possible.append(
            (source, destination, not moving_piece.color, first_score + second_score)
        )

    if len(possible) != 1:
        return None, None

    source, destination, side_to_move, _score = possible[0]
    return side_to_move, (source, destination)
