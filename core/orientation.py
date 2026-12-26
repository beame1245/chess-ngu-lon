"""Infer board orientation by checking recognized piece colours at calibrated squares."""

from __future__ import annotations

from statistics import median
from typing import Mapping, Sequence

import chess
import numpy as np
from PIL import Image


def normalize_board_orientation(value: object) -> str:
    orientation = str(value).strip().lower()
    if orientation not in ("white", "black"):
        raise ValueError(f"Unknown chessboard orientation: {value!r}")
    return orientation


def player_color_from_orientation(orientation: object) -> chess.Color:
    """The side at the bottom of the board is the user side for this app."""
    normalized = normalize_board_orientation(orientation)
    return chess.WHITE if normalized == "white" else chess.BLACK


def _median_square_pitch(
    centers: Mapping[str, Sequence[int]],
) -> float:
    distances: list[float] = []
    for file_name in "abcdefgh":
        for rank in "12345678":
            x, y = map(float, centers[f"{file_name}{rank}"])
            if file_name != "h":
                nx, ny = map(float, centers[f"{chr(ord(file_name) + 1)}{rank}"])
                distances.append(float(np.hypot(nx - x, ny - y)))
            if rank != "8":
                nx, ny = map(float, centers[f"{file_name}{int(rank) + 1}"])
                distances.append(float(np.hypot(nx - x, ny - y)))
    if not distances:
        return 0.0
    return float(median(distances))


def _piece_patch_luminance(
    rgb: np.ndarray,
    x: float,
    y: float,
    radius: int,
) -> float | None:
    cx, cy = int(round(x)), int(round(y))
    x1, x2 = cx - radius, cx + radius + 1
    y1, y2 = cy - radius, cy + radius + 1
    if x1 < 0 or y1 < 0 or x2 > rgb.shape[1] or y2 > rgb.shape[0]:
        return None
    patch = rgb[y1:y2, x1:x2, :3].astype(np.float32)
    luminance = (
        0.2126 * patch[:, :, 0]
        + 0.7152 * patch[:, :, 1]
        + 0.0722 * patch[:, :, 2]
    )
    # Median is robust to the outline and anti-aliased edges of piece artwork.
    return float(np.median(luminance))


def infer_orientation_from_piece_colours(
    screenshot: Image.Image,
    monitor: Mapping[str, int],
    square_profiles: Mapping[str, Mapping[str, Sequence[int]]],
    placement: str,
    *,
    minimum_pieces_per_colour: int = 2,
    minimum_score_margin: float = 28.0,
) -> tuple[str | None, dict[str, float]]:
    """Choose the calibrated orientation whose square coordinates match piece colours.

    The recognizer supplies a standard White-view piece placement. For each saved
    orientation profile, this function samples the centre of every recognized
    occupied square. The correct profile maps White pieces to light pixels and
    Black pieces to dark pixels; the 180-degree-wrong profile reverses that match.

    Returns no orientation when too few pieces or too little score separation exists.
    """
    required = {
        f"{file_name}{rank}"
        for file_name in "abcdefgh"
        for rank in "12345678"
    }
    try:
        board = chess.Board(f"{placement} w - - 0 1")
    except ValueError:
        return None, {}

    rgb = np.asarray(screenshot.convert("RGB"), dtype=np.uint8)
    monitor_left = int(monitor.get("left", 0))
    monitor_top = int(monitor.get("top", 0))
    scores: dict[str, float] = {}
    diagnostics: dict[str, float] = {}

    for orientation in ("white", "black"):
        centers = square_profiles.get(orientation, {})
        if not required.issubset(centers):
            continue
        pitch = _median_square_pitch(centers)
        if pitch <= 0:
            continue
        radius = max(2, int(round(pitch * 0.09)))

        white_luminances: list[float] = []
        black_luminances: list[float] = []
        for square, piece in board.piece_map().items():
            name = chess.square_name(square)
            gx, gy = map(float, centers[name])
            luminance = _piece_patch_luminance(
                rgb,
                gx - monitor_left,
                gy - monitor_top,
                radius,
            )
            if luminance is None:
                continue
            if piece.color == chess.WHITE:
                white_luminances.append(luminance)
            else:
                black_luminances.append(luminance)

        diagnostics[f"{orientation}_white_samples"] = float(len(white_luminances))
        diagnostics[f"{orientation}_black_samples"] = float(len(black_luminances))
        if (
            len(white_luminances) < minimum_pieces_per_colour
            or len(black_luminances) < minimum_pieces_per_colour
        ):
            continue

        # A correct mapping yields bright samples at White pieces and dark
        # samples at Black pieces. The score is a normalized contrast margin.
        white_level = float(median(white_luminances))
        black_level = float(median(black_luminances))
        scores[orientation] = white_level - black_level
        diagnostics[f"{orientation}_contrast"] = scores[orientation]

    if len(scores) != 2:
        return None, diagnostics

    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_orientation, best_score = ordered[0]
    second_score = ordered[1][1]
    if best_score < minimum_score_margin:
        return None, diagnostics
    if best_score - second_score < minimum_score_margin:
        return None, diagnostics

    return best_orientation, diagnostics
