"""Adaptive search-time allocation based on branching and MultiPV ambiguity."""

from __future__ import annotations

from typing import Any, Sequence

import chess


def _score_cp(info: dict[str, Any], pov: chess.Color) -> int | None:
    score = info.get("score")
    if score is None:
        return None
    try:
        value = score.pov(pov).score(mate_score=100_000)
        return int(value) if value is not None else None
    except (AttributeError, TypeError, ValueError):
        return None


def choose_think_time(
    board: chess.Board,
    multipv: Sequence[dict[str, Any]],
    max_seconds: float = 180.0,
) -> tuple[float, float, str]:
    """Return (seconds, complexity 0..1, explanation)."""
    legal = list(board.legal_moves)
    if not legal:
        raise ValueError("Vị trí không có nước đi hợp lệ.")
    if len(legal) == 1:
        return min(0.08, max_seconds), 0.0, "Chỉ có một nước hợp lệ"

    branch = min(1.0, (len(legal) - 1) / 28.0)
    tactical_count = sum(
        1 for move in legal if board.is_capture(move) or board.gives_check(move)
    )
    tactical = min(1.0, tactical_count / 8.0)

    scores = [
        score
        for score in (_score_cp(item, board.turn) for item in multipv)
        if score is not None
    ]
    if len(scores) >= 2:
        gap = abs(scores[0] - scores[1])
        ambiguity = 1.0 - min(1.0, gap / 450.0)
    else:
        gap = None
        ambiguity = 0.55

    complexity = min(
        1.0,
        0.28 * branch
        + 0.25 * tactical
        + 0.47 * ambiguity
        + (0.12 if board.is_check() else 0.0),
    )

    cap = max(0.08, min(180.0, float(max_seconds)))
    scaled = max(0.0, min(1.0, (complexity - 0.20) / 0.80))
    # The curved scale keeps clear positions fast and reserves minutes
    # for positions with genuinely close alternatives and tactical branches.
    # A steeper curve avoids spending tens of seconds on merely close-looking
    # positions. Only near-maximal complexity should approach the 2–3 minute cap.
    seconds = 0.08 + (cap - 0.08) * (scaled ** 6.0)
    seconds = max(0.08, min(cap, seconds))

    detail = (
        f"{len(legal)} nước hợp lệ, {tactical_count} nước chiến thuật; "
        + (
            f"chênh lệch top 2 khoảng {gap} cp"
            if gap is not None
            else "chưa đủ dữ liệu để so sánh top 2"
        )
    )
    return round(seconds, 2), round(complexity, 3), detail
