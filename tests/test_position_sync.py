import chess

from core.position_sync import match_legal_move_sequence


def test_matches_single_observed_move():
    board = chess.Board()
    after = board.copy()
    after.push_uci("e2e4")

    sequence = match_legal_move_sequence(board, after.board_fen())

    assert sequence is not None
    assert [move.uci() for move in sequence] == ["e2e4"]


def test_matches_two_moves_when_one_screen_scan_was_missed():
    board = chess.Board()
    after = board.copy()
    after.push_uci("e2e4")
    after.push_uci("e7e5")

    sequence = match_legal_move_sequence(board, after.board_fen())

    assert sequence is not None
    assert [move.uci() for move in sequence] == ["e2e4", "e7e5"]


def test_returns_empty_sequence_for_unchanged_board():
    board = chess.Board()
    assert match_legal_move_sequence(board, board.board_fen()) == []


def test_does_not_guess_unreachable_placement():
    board = chess.Board()
    assert match_legal_move_sequence(board, "8/8/8/8/8/8/8/K6k") is None


def test_handles_capture_and_reply_between_scans():
    board = chess.Board()
    for uci in ("e2e4", "d7d5", "e4d5", "d8d5"):
        board.push_uci(uci)

    before = chess.Board()
    before.push_uci("e2e4")
    before.push_uci("d7d5")

    sequence = match_legal_move_sequence(before, board.board_fen())

    assert sequence is not None
    assert [move.uci() for move in sequence] == ["e4d5", "d8d5"]



def test_matches_three_plies_when_multiple_scans_were_missed():
    board = chess.Board()
    after = board.copy()
    for move in ("e2e4", "e7e5", "g1f3"):
        after.push_uci(move)

    sequence = match_legal_move_sequence(
        board,
        after.board_fen(),
        max_plies=3,
        max_nodes=50000,
    )

    assert sequence is not None
    assert [move.uci() for move in sequence] == ["e2e4", "e7e5", "g1f3"]
