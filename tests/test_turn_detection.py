import chess
import numpy as np
from PIL import Image, ImageDraw

from core.turn_detection import infer_side_to_move_from_last_move_highlight


def build_board_image(board, highlighted, flipped=False, square_size=80):
    image = Image.new("RGB", (8 * square_size, 8 * square_size))
    draw = ImageDraw.Draw(image)
    light = (238, 238, 210)
    dark = (118, 150, 86)
    source_hi = (246, 246, 105)
    dest_hi = (186, 202, 68)

    centers = {}
    for file_index, file_name in enumerate("abcdefgh"):
        for rank in range(1, 9):
            if not flipped:
                x_index = file_index
                y_index = 8 - rank
            else:
                x_index = 7 - file_index
                y_index = rank - 1

            x1, y1 = x_index * square_size, y_index * square_size
            x2, y2 = x1 + square_size, y1 + square_size
            is_light = (file_index + rank - 1) % 2 == 1
            colour = light if is_light else dark
            square = f"{file_name}{rank}"
            if square == highlighted[0]:
                colour = source_hi if is_light else (180, 190, 65)
            elif square == highlighted[1]:
                colour = dest_hi if is_light else (170, 190, 55)
            draw.rectangle((x1, y1, x2 - 1, y2 - 1), fill=colour)

            piece = board.piece_at(chess.parse_square(square))
            if piece is not None:
                piece_colour = (242, 242, 235) if piece.color == chess.WHITE else (48, 48, 48)
                draw.ellipse(
                    (
                        x1 + square_size * 0.27,
                        y1 + square_size * 0.27,
                        x1 + square_size * 0.73,
                        y1 + square_size * 0.73,
                    ),
                    fill=piece_colour,
                    outline=(25, 25, 25),
                    width=2,
                )

            centers[square] = [
                x1 + square_size // 2,
                y1 + square_size // 2,
            ]

    return image, centers


def test_white_last_move_highlight_infers_black_to_move():
    board = chess.Board()
    move = chess.Move.from_uci("e2e4")
    board.push(move)
    image, centers = build_board_image(board, ("e2", "e4"))

    turn, squares = infer_side_to_move_from_last_move_highlight(
        image,
        {"left": 0, "top": 0},
        centers,
        board.board_fen(),
    )

    assert turn == chess.BLACK
    assert set(squares or ()) == {"e2", "e4"}


def test_black_last_move_highlight_infers_white_to_move():
    board = chess.Board()
    board.push_uci("e2e4")
    board.push_uci("e7e5")
    image, centers = build_board_image(board, ("e7", "e5"))

    turn, squares = infer_side_to_move_from_last_move_highlight(
        image,
        {"left": 0, "top": 0},
        centers,
        board.board_fen(),
    )

    assert turn == chess.WHITE
    assert set(squares or ()) == {"e7", "e5"}


def test_without_last_move_highlights_does_not_guess():
    board = chess.Board()
    board.push_uci("e2e4")
    image, centers = build_board_image(board, ("a1", "h8"))
    # Restore ordinary colours for all squares; no visible last-move marker.
    image, centers = build_board_image(board, ("x0", "x1"))

    turn, squares = infer_side_to_move_from_last_move_highlight(
        image,
        {"left": 0, "top": 0},
        centers,
        board.board_fen(),
    )

    assert turn is None
    assert squares is None



def test_last_move_highlight_is_also_read_when_black_is_at_bottom():
    board = chess.Board()
    board.push_uci("e2e4")
    board.push_uci("e7e5")
    image, centers = build_board_image(
        board,
        ("e7", "e5"),
        flipped=True,
    )

    turn, squares = infer_side_to_move_from_last_move_highlight(
        image,
        {"left": 0, "top": 0},
        centers,
        board.board_fen(),
    )

    assert turn == chess.WHITE
    assert set(squares or ()) == {"e7", "e5"}
