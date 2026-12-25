import chess

from core.mouse_clicker import promotion_coordinate_key


def test_all_32_final_files_and_piece_types_have_independent_keys():
    keys = set()
    for destination_index, destination_file in enumerate("abcdefgh"):
        source_file = "b" if destination_index == 0 else "abcdefgh"[destination_index - 1]
        for suffix, _piece in (
            ("q", chess.QUEEN),
            ("r", chess.ROOK),
            ("b", chess.BISHOP),
            ("n", chess.KNIGHT),
        ):
            white_move = chess.Move.from_uci(
                f"{source_file}7{destination_file}8{suffix}"
            )
            black_move = chess.Move.from_uci(
                f"{source_file}2{destination_file}1{suffix}"
            )
            expected = f"{destination_file}_{suffix}"
            assert promotion_coordinate_key(white_move) == expected
            assert promotion_coordinate_key(black_move) == expected
            keys.add(expected)
    assert len(keys) == 32


def test_capture_promotion_uses_the_destination_file_not_start_file():
    # A white pawn from b7 captures on c8 and becomes a knight.
    white_capture_promotion = chess.Move.from_uci("b7c8n")
    assert promotion_coordinate_key(white_capture_promotion) == "c_n"

    # A black pawn from b2 captures on a1 and becomes a rook.
    black_capture_promotion = chess.Move.from_uci("b2a1r")
    assert promotion_coordinate_key(black_capture_promotion) == "a_r"
