"""Reconcile an observed piece placement against one or more legal moves."""

from __future__ import annotations

from typing import Sequence

import chess


def match_legal_move_sequence(
    board: chess.Board,
    observed_placement: str,
    *,
    max_plies: int = 2,
    max_nodes: int = 6000,
) -> list[chess.Move] | None:
    """Return the unique shortest legal move sequence that reaches the placement.

    The screen recognizer may miss a scan while the opponent moves, or capture
    the board after our click and the opponent's reply. Searching two plies
    prevents a single skipped screenshot from being misclassified as a broken
    position. Ambiguous paths are rejected rather than guessed.
    """
    if board.board_fen() == observed_placement:
        return []

    if max_plies < 1:
        return None

    frontier: list[tuple[chess.Board, tuple[chess.Move, ...]]] = [
        (board.copy(stack=True), ())
    ]
    visited: set[tuple[str, chess.Color, int]] = set()
    nodes = 0

    for depth in range(1, max_plies + 1):
        next_frontier: list[tuple[chess.Board, tuple[chess.Move, ...]]] = []
        matches: list[tuple[chess.Move, ...]] = []

        for current, path in frontier:
            for move in list(current.legal_moves):
                nodes += 1
                if nodes > max_nodes:
                    return None

                candidate = current.copy(stack=True)
                candidate.push(move)
                candidate_path = path + (move,)

                if candidate.board_fen() == observed_placement:
                    matches.append(candidate_path)
                    if len(matches) > 1:
                        return None
                    continue

                if depth < max_plies:
                    state_key = (
                        candidate.board_fen(),
                        candidate.turn,
                        candidate.castling_xfen(),
                        candidate.ep_square,
                        depth,
                    )
                    if state_key not in visited:
                        visited.add(state_key)
                        next_frontier.append((candidate, candidate_path))

        # Prefer the shortest path. A longer path is never examined once a
        # unique sequence at a smaller depth has been found.
        if matches:
            return list(matches[0]) if len(matches) == 1 else None

        frontier = next_frontier
        if not frontier:
            break

    return None
