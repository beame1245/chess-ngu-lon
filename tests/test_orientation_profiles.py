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
