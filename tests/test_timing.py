import chess

from core.timing import choose_think_time


class FakeScore:
    def __init__(self, value: int):
        self.value = value

    def pov(self, _color):
        return self

    def score(self, mate_score=100000):
        return self.value


def info(score: int):
    return {"score": FakeScore(score)}


def test_clear_best_move_gets_an_immediate_budget():
    board = chess.Board()
    seconds, complexity, _reason = choose_think_time(
        board,
        [info(700), info(100), info(-100)],
        max_seconds=180,
    )
    assert seconds <= 0.5
    assert complexity < 0.3


def test_close_alternatives_get_more_time_than_a_clear_best_move():
    board = chess.Board()
    clear_seconds, _, _ = choose_think_time(
        board,
        [info(700), info(100), info(-100)],
        max_seconds=180,
    )
    close_seconds, close_complexity, _ = choose_think_time(
        board,
        [info(20), info(10), info(0)],
        max_seconds=180,
    )
    assert close_seconds > clear_seconds
    assert close_complexity > 0.5


def test_hard_positions_can_still_use_the_configured_long_cap():
    board = chess.Board()
    seconds, _complexity, _reason = choose_think_time(
        board,
        [info(10), info(9), info(8)],
        max_seconds=180,
    )
    assert seconds > 1.0
    assert seconds <= 180
