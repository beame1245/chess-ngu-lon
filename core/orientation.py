"""Chessboard screen orientation helpers."""

from __future__ import annotations

import chess


def normalize_board_orientation(value: object) -> str:
    orientation = str(value).strip().lower()
    if orientation not in ("white", "black"):
        raise ValueError(f"Unknown chessboard orientation: {value!r}")
    return orientation


def player_color_from_orientation(orientation: object) -> chess.Color:
    """The side at the bottom of the board is the user side for this app."""
    normalized = normalize_board_orientation(orientation)
    return chess.WHITE if normalized == "white" else chess.BLACK
