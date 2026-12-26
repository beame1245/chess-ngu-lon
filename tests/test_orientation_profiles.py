import chess
import pytest

from core.orientation import normalize_board_orientation, player_color_from_orientation


def test_white_at_bottom_means_white_is_the_user_side():
    assert normalize_board_orientation("white") == "white"
    assert player_color_from_orientation("white") == chess.WHITE


def test_black_at_bottom_means_black_is_the_user_side():
    assert normalize_board_orientation("black") == "black"
    assert player_color_from_orientation("black") == chess.BLACK


def test_orientation_is_normalized_but_unknown_values_are_rejected():
    assert normalize_board_orientation(" BLACK ") == "black"
    with pytest.raises(ValueError):
        player_color_from_orientation("unknown")


import numpy as np
from PIL import Image, ImageDraw

from core.orientation import infer_orientation_from_piece_colours


def make_profiles(square_size=60):
    white = {}
    black = {}
    for file_index, file_name in enumerate("abcdefgh"):
        for rank in range(1, 9):
            white[file_name + str(rank)] = [
                file_index * square_size + square_size // 2,
                (8 - rank) * square_size + square_size // 2,
            ]
            black[file_name + str(rank)] = [
                (7 - file_index) * square_size + square_size // 2,
                (rank - 1) * square_size + square_size // 2,
            ]
    return {"white": white, "black": black}


def make_rendered_board(board, orientation, square_size=60):
    profiles = make_profiles(square_size)
    image = Image.new("RGB", (8 * square_size, 8 * square_size), (110, 140, 80))
    draw = ImageDraw.Draw(image)
    for rank in range(8):
        for file_index in range(8):
            colour = (235, 235, 205) if (file_index + rank) % 2 else (115, 145, 85)
            x = file_index * square_size
            y = rank * square_size
            draw.rectangle((x, y, x + square_size - 1, y + square_size - 1), fill=colour)

    centers = profiles[orientation]
    for square, piece in board.piece_map().items():
        name = chess.square_name(square)
        cx, cy = centers[name]
        fill = (245, 245, 238) if piece.color == chess.WHITE else (48, 48, 48)
        draw.ellipse(
            (cx - 17, cy - 17, cx + 17, cy + 17),
            fill=fill,
            outline=(20, 20, 20),
            width=2,
        )
    return image, profiles


def test_piece_colour_crosscheck_corrects_wrong_model_orientation_for_white_bottom():
    board = chess.Board()
    image, profiles = make_rendered_board(board, "white")

    orientation, details = infer_orientation_from_piece_colours(
        image,
        {"left": 0, "top": 0},
        profiles,
        board.board_fen(),
    )

    assert orientation == "white"
    assert details["white_contrast"] > details["black_contrast"]


def test_piece_colour_crosscheck_detects_black_bottom():
    board = chess.Board()
    image, profiles = make_rendered_board(board, "black")

    orientation, details = infer_orientation_from_piece_colours(
        image,
        {"left": 0, "top": 0},
        profiles,
        board.board_fen(),
    )

    assert orientation == "black"
    assert details["black_contrast"] > details["white_contrast"]
