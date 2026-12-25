import chess


def build_and_clean(placement: str, turn: chess.Color, castling: str):
    board = chess.Board(f"{placement} {'w' if turn else 'b'} {castling} - 0 1")
    board.castling_rights = board.clean_castling_rights()
    opposing_king = board.king(not board.turn)
    if (
        opposing_king is not None
        and not board.is_check()
        and board.attackers(board.turn, opposing_king)
    ):
        board.turn = not board.turn
    return board


def test_removes_castling_rights_when_kings_left_home_squares():
    placement = "6k1/8/8/8/8/8/8/6K1"
    board = build_and_clean(placement, chess.WHITE, "KQkq")
    assert board.castling_xfen() == "-"
    assert board.is_valid()


def test_infers_turn_when_selected_side_attacks_nonmoving_king():
    # White rook on h1 attacks the black king on h8. Black must be to move.
    placement = "7k/8/8/8/8/8/8/K6R"
    board = build_and_clean(placement, chess.WHITE, "-")
    assert board.turn == chess.BLACK
    assert board.is_check()
    assert board.is_valid()


def test_keeps_standard_starting_castling_rights():
    board = build_and_clean(chess.STARTING_BOARD_FEN, chess.WHITE, "KQkq")
    assert board.castling_xfen() == "KQkq"
    assert board.is_valid()
