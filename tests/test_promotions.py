import chess

from core.mouse_clicker import promotion_coordinate_key


def test_every_pawn_file_and_piece_has_an_independent_promotion_key():
    keys = set()
    for file_name in "abcdefgh":
        for suffix, piece in (
            ("q", chess.QUEEN),
            ("r", chess.ROOK),
            ("b", chess.BISHOP),
            ("n", chess.KNIGHT),
        ):
            move = chess.Move.from_uci(f"{file_name}7{file_name}8{suffix}")
            key = promotion_coordinate_key(move)
            assert key == f"{file_name}_{suffix}"
            keys.add(key)
    assert len(keys) == 32


def test_black_pawn_promotion_uses_its_starting_file():
    move = chess.Move.from_uci("h2h1n")
    assert promotion_coordinate_key(move) == "h_n"
