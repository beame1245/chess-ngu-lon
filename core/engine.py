"""Download the official stable Stockfish build and request one best move."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import chess
import chess.engine

from core.timing import choose_think_time

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = ROOT / "engines"
RELEASE_API = "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest"


def find_stockfish() -> Path | None:
    candidates = [ENGINE_DIR / "stockfish.exe", ROOT / "stockfish.exe"]
    candidates.extend(ENGINE_DIR.glob("**/stockfish*.exe"))
    for path in candidates:
        if path.is_file():
            return path
    return None


def install_stockfish() -> Path:
    """Download the latest stable Windows x86-64 asset from official Stockfish GitHub."""
    ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Chess-Ngu-Lon-Click-Assistant",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        release = json.loads(response.read().decode("utf-8"))

    assets = release.get("assets", [])
    windows_assets = [
        item for item in assets
        if "windows" in item.get("name", "").lower()
        and any(token in item.get("name", "").lower() for token in ("x86-64", "x86_64", "x64"))
    ]
    archives = [
        item for item in windows_assets
        if item.get("name", "").lower().endswith(".zip")
    ]
    executables = [
        item for item in windows_assets
        if item.get("name", "").lower().endswith(".exe")
    ]
    candidates = archives or executables
    if not candidates:
        raise RuntimeError(
            "Không tìm thấy bản Windows x86-64 trong release Stockfish chính thức."
        )

    selected = candidates[0]
    url = selected.get("browser_download_url")
    if not url:
        raise RuntimeError("Release Stockfish không có URL tải hợp lệ.")

    file_name = selected["name"]
    download_path = ENGINE_DIR / file_name
    download_request = urllib.request.Request(
        url, headers={"User-Agent": "Chess-Ngu-Lon-Click-Assistant"}
    )
    with urllib.request.urlopen(download_request, timeout=180) as response:
        with download_path.open("wb") as output:
            shutil.copyfileobj(response, output)

    if file_name.lower().endswith(".zip"):
        base = ENGINE_DIR.resolve()
        with zipfile.ZipFile(download_path) as archive:
            exe_names = [
                name for name in archive.namelist()
                if name.lower().endswith(".exe")
                and "stockfish" in Path(name).name.lower()
            ]
            if not exe_names:
                raise RuntimeError("Gói Stockfish tải về không chứa file EXE.")
            # Keep the adjacent NNUE/network files from the official archive.
            for member in archive.infolist():
                target = (ENGINE_DIR / member.filename).resolve()
                if target != base and base not in target.parents:
                    raise RuntimeError("Gói Stockfish chứa đường dẫn giải nén không an toàn.")
                archive.extract(member, ENGINE_DIR)
    elif file_name.lower().endswith(".exe"):
        shutil.copy2(download_path, ENGINE_DIR / "stockfish.exe")
    else:
        raise RuntimeError(f"Định dạng Stockfish chưa được hỗ trợ: {file_name}")

    engine_path = find_stockfish()
    if engine_path is None:
        raise RuntimeError("Đã tải Stockfish nhưng không tìm thấy file thực thi.")
    return engine_path


def _analyse_cancellable(
    engine: chess.engine.SimpleEngine,
    board: chess.Board,
    seconds: float,
    multipv: int,
    cancel_event: threading.Event | None,
) -> dict[str, Any]:
    """Wait for engine info while checking Stop/Tab between search updates."""
    analysis = engine.analysis(
        board,
        chess.engine.Limit(time=seconds),
        multipv=multipv,
    )
    try:
        for _info in analysis:
            if cancel_event is not None and cancel_event.is_set():
                analysis.stop()
                raise InterruptedError("Stockfish analysis was stopped.")
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Stockfish analysis was stopped.")
        if multipv > 1:
            return [dict(item) for item in analysis.multipv]
        return dict(analysis.info)
    finally:
        try:
            analysis.stop()
        except Exception:
            pass


def analyze_best_move(
    board: chess.Board,
    max_seconds: float = 180.0,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Probe briefly, allocate an adaptive budget, and return exactly one best move."""
    legal_count = board.legal_moves.count()
    if legal_count == 0:
        raise ValueError("Vị trí không có nước đi hợp lệ.")
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Stockfish analysis was stopped.")

    engine_path = find_stockfish() or install_stockfish()
    engine: chess.engine.SimpleEngine | None = None
    try:
        engine = chess.engine.SimpleEngine.popen_uci(
            str(engine_path),
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        options = engine.options
        configure: dict[str, Any] = {}
        if "Threads" in options:
            configure["Threads"] = 2
        if "Hash" in options:
            configure["Hash"] = 128
        if configure:
            engine.configure(configure)

        probe_time = 0.0
        if legal_count == 1:
            search_seconds, complexity, reason = 0.08, 0.0, "Chỉ có một nước hợp lệ"
            result = _analyse_cancellable(
                engine, board, search_seconds, 1, cancel_event
            )
        else:
            probe_time = min(0.22, max(0.05, float(max_seconds) * 0.02))
            probe = _analyse_cancellable(
                engine, board, probe_time, min(3, legal_count), cancel_event
            )
            remaining_budget = max(0.08, float(max_seconds) - probe_time)
            probe_items = probe if isinstance(probe, list) else [probe]
            search_seconds, complexity, reason = choose_think_time(
                board, probe_items, max_seconds=remaining_budget
            )
            result = _analyse_cancellable(
                engine, board, search_seconds, 1, cancel_event
            )

        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Stockfish analysis was stopped.")

        principal_variation = result.get("pv") or []
        if not principal_variation:
            raise RuntimeError("Stockfish không trả về nước đi tốt nhất.")
        move = principal_variation[0]
        if move not in board.legal_moves:
            raise RuntimeError("Stockfish trả về một nước không hợp lệ.")

        score = result.get("score")
        score_cp = score.pov(board.turn).score(mate_score=100_000) if score else None
        if score_cp is None:
            evaluation = "?"
        elif abs(score_cp) >= 99_000:
            evaluation = f"M{abs(100_000 - abs(score_cp))}"
            if score_cp < 0:
                evaluation = "-" + evaluation
        else:
            evaluation = f"{score_cp / 100:+.2f}"

        return {
            "uci": move.uci(),
            "san": board.san(move),
            "evaluation": evaluation,
            "depth": result.get("depth"),
            "seconds": round(search_seconds + probe_time, 2),
            "complexity": complexity,
            "reason": reason,
        }
    finally:
        if engine is not None:
            try:
                engine.quit()
            except chess.engine.EngineError:
                pass
