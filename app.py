"""Chess Ngu Lon: screen recognition + Stockfish + two-click move execution."""

from __future__ import annotations

import json
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

import chess

from core.engine import analyze_best_move
from core.hotkeys import GlobalInput
from core.mouse_clicker import click_move
from core.recognition import Detection, capture_and_recognize, monitor_list

ROOT = Path(__file__).resolve().parent
SETTINGS_FILE = ROOT / "settings.json"
FILES = "abcdefgh"
RANKS = "12345678"
SQUARE_ORDER = [f"{file_name}{rank}" for file_name in FILES for rank in RANKS]
DEFAULT_INTERVAL = 0.8
DEFAULT_MAX_THINK = 180.0
MIN_CONFIDENCE = 0.58


def load_centers() -> dict[str, list[int]]:
    try:
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        saved = raw.get("square_centers", {})
        valid: dict[str, list[int]] = {}
        for square in SQUARE_ORDER:
            point = saved.get(square)
            if (
                isinstance(point, list)
                and len(point) == 2
                and all(isinstance(value, (int, float)) for value in point)
            ):
                valid[square] = [int(point[0]), int(point[1])]
        return valid
    except (OSError, json.JSONDecodeError, AttributeError, TypeError):
        return {}


def save_centers(centers: dict[str, list[int]]) -> None:
    payload = {"square_centers": centers}
    SETTINGS_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def match_observed_move(
    board: chess.Board,
    new_placement: str,
) -> chess.Move | None:
    matches: list[chess.Move] = []
    for move in list(board.legal_moves):
        candidate = board.copy(stack=True)
        candidate.push(move)
        if candidate.board_fen() == new_placement:
            matches.append(move)
    return matches[0] if len(matches) == 1 else None


class ChessNguLonApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Chess Ngu Lon — Stockfish Click Assistant")
        self.root.geometry("900x700")
        self.root.minsize(820, 640)

        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.global_input = GlobalInput(self.events)

        self.monitors: list[dict[str, int]] = []
        self.monitor_names: list[str] = []
        self.square_centers = load_centers()

        self.monitor_var = tk.StringVar()
        self.player_color_var = tk.StringVar(value="Trắng")
        self.first_turn_var = tk.StringVar(value="Trắng")
        self.castling_var = tk.StringVar(value="KQkq")
        self.fen_var = tk.StringVar(value="")
        self.interval_var = tk.StringVar(value=str(DEFAULT_INTERVAL))
        self.max_think_var = tk.StringVar(value=str(int(DEFAULT_MAX_THINK)))

        self.status_var = tk.StringVar(value="Sẵn sàng. Hiệu chỉnh 64 ô trước khi bắt đầu.")
        self.calibration_var = tk.StringVar()
        self.position_var = tk.StringVar(value="Chưa nhận diện bàn cờ.")
        self.move_var = tk.StringVar(value="Chưa có nước đi.")
        self.think_var = tk.StringVar(value="Thời gian phân tích: —")
        self.engine_var = tk.StringVar(value="Stockfish: sẽ tự tải khi cần.")

        self.running = False
        self.calibrating = False
        self._calibration_index = 0
        self._calibration_armed_after = 0.0

        self.stop_event = threading.Event()
        self.scan_thread: threading.Thread | None = None
        self.board: chess.Board | None = None
        self._configured_start_board: chess.Board | None = None
        self._player_color = chess.WHITE
        self._stable_placement: str | None = None
        self._stable_hits = 0
        self._analysis_busy = False
        self._analyzed_fen: str | None = None
        self._pending_click: dict[str, Any] | None = None

        self._build_ui()
        self._refresh_monitors()
        self._refresh_calibration_status()

        try:
            self.global_input.start()
        except Exception as exc:
            self.status_var.set(f"Không khởi động được global hotkey/mouse listener: {exc}")

        self.root.after(80, self._process_events)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)

        ttk.Label(
            outer,
            text="CHESS NGU LON",
            font=("Segoe UI", 20, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="Screen recognition  •  Stockfish  •  Click nguồn → click đích",
        ).pack(anchor="w", pady=(0, 12))

        monitor_box = ttk.LabelFrame(outer, text="1. Màn hình và chế độ hoạt động", padding=10)
        monitor_box.pack(fill="x", pady=(0, 10))

        ttk.Label(monitor_box, text="Màn hình:").grid(row=0, column=0, sticky="w")
        self.monitor_combo = ttk.Combobox(
            monitor_box,
            textvariable=self.monitor_var,
            state="readonly",
            width=28,
        )
        self.monitor_combo.grid(row=0, column=1, padx=6, sticky="w")
        ttk.Button(
            monitor_box,
            text="Làm mới",
            command=self._refresh_monitors,
        ).grid(row=0, column=2, padx=(0, 12))

        ttk.Label(monitor_box, text="Quét mỗi (giây):").grid(row=0, column=3, sticky="e")
        ttk.Entry(monitor_box, textvariable=self.interval_var, width=7).grid(
            row=0, column=4, padx=5, sticky="w"
        )
        ttk.Label(monitor_box, text="Tối đa suy nghĩ (giây):").grid(
            row=0, column=5, padx=(12, 0), sticky="e"
        )
        ttk.Entry(monitor_box, textvariable=self.max_think_var, width=7).grid(
            row=0, column=6, padx=5, sticky="w"
        )

        ttk.Label(monitor_box, text="Bên của bạn:").grid(row=1, column=0, sticky="w", pady=(9, 0))
        ttk.Combobox(
            monitor_box,
            textvariable=self.player_color_var,
            values=("Trắng", "Đen"),
            state="readonly",
            width=10,
        ).grid(row=1, column=1, padx=6, sticky="w", pady=(9, 0))

        ttk.Label(monitor_box, text="Lượt đầu tiên:").grid(
            row=1, column=2, sticky="e", pady=(9, 0)
        )
        ttk.Combobox(
            monitor_box,
            textvariable=self.first_turn_var,
            values=("Trắng", "Đen"),
            state="readonly",
            width=10,
        ).grid(row=1, column=3, padx=6, sticky="w", pady=(9, 0))

        ttk.Label(monitor_box, text="Nhập thành:").grid(
            row=1, column=4, sticky="e", pady=(9, 0)
        )
        ttk.Entry(monitor_box, textvariable=self.castling_var, width=10).grid(
            row=1, column=5, padx=5, sticky="w", pady=(9, 0)
        )
        ttk.Label(monitor_box, text="(đầu ván thường là KQkq)").grid(
            row=1, column=6, sticky="w", pady=(9, 0)
        )

        fen_box = ttk.LabelFrame(
            outer,
            text="2. FEN ban đầu (để trống nếu bắt đầu từ thế cờ chuẩn hoặc tự nhập lượt/nhập thành)",
            padding=10,
        )
        fen_box.pack(fill="x", pady=(0, 10))
        ttk.Entry(fen_box, textvariable=self.fen_var).pack(fill="x")
        ttk.Label(
            fen_box,
            text="Khi vào giữa ván, nhập FEN đầy đủ vì ảnh không cho biết lượt đi, quyền nhập thành và ô en-passant.",
            foreground="#666666",
            wraplength=850,
        ).pack(anchor="w", pady=(5, 0))

        calibration_box = ttk.LabelFrame(outer, text="3. Hiệu chỉnh 64 tọa độ", padding=10)
        calibration_box.pack(fill="x", pady=(0, 10))
        row = ttk.Frame(calibration_box)
        row.pack(fill="x")
        self.calibration_button = ttk.Button(
            row,
            text="HIỆU CHỈNH 64 Ô",
            command=self._toggle_calibration,
        )
        self.calibration_button.pack(side="left")
        ttk.Label(
            row,
            textvariable=self.calibration_var,
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left", padx=12)
        ttk.Label(
            calibration_box,
            text="Thứ tự: a1, a2, …, a8, b1, …, h8. Khi được hỏi ô nào, click đúng tâm ô đó trên bàn cờ. Chỉ click một lần, không kéo.",
            foreground="#555555",
            wraplength=850,
        ).pack(anchor="w", pady=(7, 0))

        action_row = ttk.Frame(outer)
        action_row.pack(fill="x", pady=(0, 10))
        self.start_button = ttk.Button(
            action_row,
            text="BẮT ĐẦU",
            command=self._toggle_running,
        )
        self.start_button.pack(side="left")
        ttk.Button(
            action_row,
            text="DỪNG",
            command=self._stop,
        ).pack(side="left", padx=8)
        ttk.Label(
            action_row,
            text="Tab: bắt đầu/dừng toàn cục     F8: ẩn/hiện cửa sổ",
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left", padx=12)

        info = ttk.LabelFrame(outer, text="4. Trạng thái", padding=12)
        info.pack(fill="both", expand=True)
        ttk.Label(
            info,
            textvariable=self.status_var,
            font=("Segoe UI", 11, "bold"),
            wraplength=850,
            justify="left",
        ).pack(anchor="w")
        ttk.Separator(info).pack(fill="x", pady=9)
        ttk.Label(info, textvariable=self.position_var, wraplength=850).pack(
            anchor="w", pady=(0, 8)
        )
        ttk.Label(
            info,
            textvariable=self.move_var,
            font=("Segoe UI", 20, "bold"),
            wraplength=850,
        ).pack(anchor="w")
        ttk.Label(info, textvariable=self.think_var, wraplength=850).pack(
            anchor="w", pady=(4, 8)
        )
        ttk.Label(
            info,
            textvariable=self.engine_var,
            foreground="#555555",
            wraplength=850,
        ).pack(anchor="w")

        ttk.Label(
            outer,
            text="F8 chỉ ẩn cửa sổ, không dừng chương trình. Tab luôn có hiệu lực kể cả khi cửa sổ đang ẩn.",
            foreground="#666666",
            wraplength=850,
        ).pack(anchor="w", pady=(9, 0))

    def _refresh_monitors(self) -> None:
        try:
            self.monitors = monitor_list()
        except Exception as exc:
            self.monitors = []
            self.status_var.set(f"Không liệt kê được màn hình: {exc}")
            return

        self.monitor_names = [
            f"Màn hình {index + 1} — {monitor['width']}×{monitor['height']}"
            for index, monitor in enumerate(self.monitors)
        ]
        self.monitor_combo["values"] = self.monitor_names
        if self.monitor_names:
            if self.monitor_var.get() not in self.monitor_names:
                self.monitor_combo.current(0)
        else:
            self.monitor_var.set("Không tìm thấy màn hình")

    def _selected_monitor_index(self) -> int:
        index = self.monitor_combo.current()
        if index < 0 or index >= len(self.monitors):
            raise ValueError("Hãy chọn một màn hình hợp lệ.")
        return index

    def _refresh_calibration_status(self) -> None:
        count = sum(1 for square in SQUARE_ORDER if square in self.square_centers)
        self.calibration_var.set(f"Đã lưu {count}/64 tọa độ")
        if count == 64:
            self.calibration_button.configure(text="HIỆU CHỈNH LẠI 64 Ô")

    def _toggle_calibration(self) -> None:
        if self.calibrating:
            self.calibrating = False
            self.calibration_button.configure(text="HIỆU CHỈNH 64 Ô")
            self.status_var.set("Đã hủy hiệu chỉnh. Tọa độ đã lưu trước đó không bị thay đổi.")
            return

        if self.running:
            self._stop()

        if not self.monitors:
            self._refresh_monitors()
        if not self.monitors:
            messagebox.showerror("Không có màn hình", "Không tìm thấy màn hình để hiệu chỉnh.")
            return

        try:
            self._selected_monitor_index()
        except ValueError as exc:
            messagebox.showerror("Chọn màn hình", str(exc))
            return

        self.square_centers = {}
        self._calibration_index = 0
        self.calibrating = True
        # Ignore the mouse click that pressed the calibration button.
        self._calibration_armed_after = time.monotonic() + 0.7
        self.calibration_button.configure(text="HỦY HIỆU CHỈNH")
        self._show_calibration_prompt()

    def _show_calibration_prompt(self) -> None:
        square = SQUARE_ORDER[self._calibration_index]
        self.status_var.set(
            f"HIỆU CHỈNH: hãy click đúng tâm ô {square} "
            f"({self._calibration_index + 1}/64)."
        )
        self.calibration_var.set(
            f"Đang chờ {square} — {self._calibration_index + 1}/64"
        )

    def _accept_calibration_click(self, point: tuple[int, int]) -> None:
        if not self.calibrating or time.monotonic() < self._calibration_armed_after:
            return

        square = SQUARE_ORDER[self._calibration_index]
        self.square_centers[square] = [int(point[0]), int(point[1])]
        self._calibration_index += 1

        if self._calibration_index >= len(SQUARE_ORDER):
            self.calibrating = False
            self.calibration_button.configure(text="HIỆU CHỈNH LẠI 64 Ô")
            try:
                save_centers(self.square_centers)
            except OSError as exc:
                self.status_var.set(f"Không lưu được settings.json: {exc}")
            else:
                self.status_var.set(
                    "Đã lưu đủ 64 tọa độ. Có thể nhấn BẮT ĐẦU hoặc Tab."
                )
                self.calibration_var.set("Đã lưu 64/64 tọa độ")
        else:
            self._show_calibration_prompt()

    def _toggle_running(self) -> None:
        if self.running:
            self._stop()
        else:
            self._start()

    def _start(self) -> None:
        if self.calibrating:
            self.status_var.set("Hãy hoàn tất hoặc hủy hiệu chỉnh trước khi bắt đầu.")
            return

        missing = [square for square in SQUARE_ORDER if square not in self.square_centers]
        if missing:
            messagebox.showwarning(
                "Chưa hiệu chỉnh đủ",
                f"Còn thiếu {len(missing)} ô. Hãy hiệu chỉnh đủ 64 tọa độ trước.",
            )
            return

        if not self.monitors:
            self._refresh_monitors()
        if not self.monitors:
            return

        try:
            monitor_index = self._selected_monitor_index()
            interval = float(self.interval_var.get())
            max_think = float(self.max_think_var.get())
            if not 0.25 <= interval <= 10.0:
                raise ValueError("Chu kỳ quét phải nằm trong 0.25–10 giây.")
            if not 1.0 <= max_think <= 180.0:
                raise ValueError("Thời gian suy nghĩ tối đa phải nằm trong 1–180 giây.")

            self._player_color = (
                chess.WHITE if self.player_color_var.get() == "Trắng" else chess.BLACK
            )
            supplied_fen = self.fen_var.get().strip()
            if supplied_fen:
                initial = chess.Board(supplied_fen)
                if not initial.is_valid():
                    raise ValueError("FEN ban đầu không hợp lệ.")
                self._configured_start_board = initial
            else:
                castling = self.castling_var.get().strip() or "-"
                allowed = set("KQkq-")
                if any(char not in allowed for char in castling) or len(set(castling)) != len(castling):
                    raise ValueError("Quyền nhập thành chỉ được gồm KQkq hoặc dấu -.")
                self._configured_start_board = None
        except ValueError as exc:
            messagebox.showerror("Thiết lập chưa hợp lệ", str(exc))
            return

        self.stop_event.clear()
        self.running = True
        self.board = None
        self._stable_placement = None
        self._stable_hits = 0
        self._analysis_busy = False
        self._analyzed_fen = None
        self._pending_click = None
        self.move_var.set("Đang tìm bàn cờ…")
        self.position_var.set("Đang chờ hai lần nhận diện ổn định.")
        self.status_var.set("Đang quét màn hình. Sẽ chờ đến lượt bên bạn.")
        self.start_button.configure(text="ĐANG CHẠY — TAB ĐỂ DỪNG")

        self.scan_thread = threading.Thread(
            target=self._scan_loop,
            args=(monitor_index, interval),
            daemon=True,
        )
        self.scan_thread.start()

    def _stop(self, reason: str | None = None) -> None:
        self.running = False
        self.stop_event.set()
        self._pending_click = None
        self.start_button.configure(text="BẮT ĐẦU")
        if self.board is not None:
            self.fen_var.set(self.board.fen())
        self.status_var.set(reason or "Đã dừng.")
        self.move_var.set("Đã dừng click tự động.")

    def _scan_loop(self, monitor_index: int, interval: float) -> None:
        while not self.stop_event.is_set():
            try:
                detection = capture_and_recognize(monitor_index)
                self.events.put(("detection", detection))
            except Exception as exc:
                self.events.put(("scan_error", str(exc)))
            self.stop_event.wait(interval)

    def _handle_detection(self, detection: Detection) -> None:
        if not self.running:
            return

        if detection.confidence is not None and detection.confidence < MIN_CONFIDENCE:
            self.status_var.set(
                f"Độ tin cậy nhận diện thấp ({detection.confidence:.0%}); đang bỏ qua ảnh này."
            )
            self._stable_placement = None
            self._stable_hits = 0
            return

        self.position_var.set(
            f"Hướng bàn trong ảnh: {detection.orientation} · "
            + (
                f"confidence {detection.confidence:.0%}"
                if detection.confidence is not None
                else "không có confidence"
            )
        )

        if detection.placement == self._stable_placement:
            self._stable_hits += 1
        else:
            self._stable_placement = detection.placement
            self._stable_hits = 1

        # Require two consecutive identical recognitions to avoid reacting
        # to an animation frame or a temporary misread.
        if self._stable_hits < 2:
            self.status_var.set("Đang xác nhận vị trí bàn cờ…")
            return

        self._process_stable_position(detection.placement)

    def _initialize_board(self, placement: str) -> None:
        if self._configured_start_board is not None:
            board = self._configured_start_board.copy(stack=True)
            if board.board_fen() != placement:
                self.status_var.set(
                    "FEN bạn nhập không khớp ảnh bàn cờ. Kiểm tra FEN hoặc hiệu chỉnh lại."
                )
                return
        else:
            turn = "w" if self.first_turn_var.get() == "Trắng" else "b"
            castling = self.castling_var.get().strip() or "-"
            try:
                board = chess.Board(f"{placement} {turn} {castling} - 0 1")
            except ValueError as exc:
                self.status_var.set(f"Không tạo được vị trí ban đầu: {exc}")
                return
            if not board.is_valid():
                self.status_var.set(
                    "Vị trí nhận diện không hợp lệ với lượt đi/quyền nhập thành đã chọn. "
                    "Hãy dùng FEN đầy đủ."
                )
                return

        self.board = board
        self.fen_var.set(board.fen())
        self.status_var.set("Đã đồng bộ bàn cờ. Đang kiểm tra lượt đi.")
        self._maybe_analyze()

    def _process_stable_position(self, placement: str) -> None:
        if self.board is None:
            self._initialize_board(placement)
            return

        if self._pending_click is not None:
            pending = self._pending_click
            if placement == pending["expected"]:
                self.board = pending["after"]
                self._pending_click = None
                self._analyzed_fen = None
                self.fen_var.set(self.board.fen())
                self.status_var.set("Đã xác nhận nước click trên bàn cờ.")
                self._maybe_analyze()
                return

            if placement == self.board.board_fen():
                elapsed = time.monotonic() - pending["started"]
                if elapsed > 9.0:
                    self._stop(
                        "Không thấy bàn cờ cập nhật sau hai click. Đã tự dừng để tránh click lặp; "
                        "kiểm tra tọa độ/cách click rồi nhấn Tab để chạy lại."
                    )
                else:
                    self.status_var.set("Đã gửi hai click; đang chờ bàn cờ cập nhật…")
                return

        if placement == self.board.board_fen():
            if self._pending_click is None:
                self._maybe_analyze()
            return

        move = match_observed_move(self.board, placement)
        if move is None:
            self._stop(
                "Vị trí mới không khớp đúng một nước hợp lệ. Đã dừng để tránh thao tác sai; "
                "hãy nhập FEN hiện tại rồi nhấn Tab."
            )
            return

        mover = "Trắng" if self.board.turn == chess.WHITE else "Đen"
        san = self.board.san(move)
        self.board.push(move)
        self._pending_click = None
        self._analyzed_fen = None
        self.fen_var.set(self.board.fen())
        self.position_var.set(
            f"Đã nhận diện nước của {mover}: {san} ({move.uci()}). "
            f"Lượt tiếp theo: {'Trắng' if self.board.turn == chess.WHITE else 'Đen'}."
        )
        self._maybe_analyze()

    def _maybe_analyze(self) -> None:
        if not self.running or self.board is None or self._pending_click is not None:
            return
        if self.board.turn != self._player_color:
            self.status_var.set("Đang chờ đối thủ đi xong; chưa đến lượt bên bạn.")
            return

        fen_snapshot = self.board.fen()
        if self._analysis_busy or self._analyzed_fen == fen_snapshot:
            return

        self._analysis_busy = True
        self._analyzed_fen = fen_snapshot
        board_copy = self.board.copy(stack=True)
        try:
            max_think = float(self.max_think_var.get())
        except ValueError:
            max_think = DEFAULT_MAX_THINK

        self.status_var.set("Đến lượt bạn. Stockfish đang phân tích một nước tốt nhất…")

        def worker() -> None:
            try:
                result = analyze_best_move(board_copy, max_seconds=max_think)
                self.events.put(("analysis_done", (fen_snapshot, result)))
            except Exception as exc:
                self.events.put(("analysis_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_analysis_done(self, payload: tuple[str, dict[str, Any]]) -> None:
        fen_snapshot, result = payload
        self._analysis_busy = False

        if not self.running or self.board is None:
            return
        if self.board.fen() != fen_snapshot:
            self._maybe_analyze()
            return

        try:
            move = chess.Move.from_uci(result["uci"])
            if move not in self.board.legal_moves:
                raise ValueError("Nước Stockfish trả về không còn hợp lệ.")
            if move.promotion is not None:
                self._stop(
                    f"Stockfish chọn {result['san']} (phong cấp). "
                    "Đã dừng trước khi click để bạn tự chọn quân phong cấp."
                )
                return

            after = self.board.copy(stack=True)
            after.push(move)
            source = chess.square_name(move.from_square)
            destination = chess.square_name(move.to_square)
            self._pending_click = {
                "expected": after.board_fen(),
                "after": after,
                "uci": move.uci(),
                "started": time.monotonic(),
            }
            self.move_var.set(
                f"Nước tốt nhất: {result['san']}  ({source} → {destination})"
            )
            self.think_var.set(
                f"Thời gian tìm kiếm: {result['seconds']:.2f}s · "
                f"độ khó ước lượng: {result['complexity']:.3f} · "
                f"depth: {result['depth'] or '—'}"
            )
            self.status_var.set(
                f"Stockfish đã chọn {result['san']}. Đang click ô {source}, "
                f"sau đó click ô {destination}."
            )

            def click_worker() -> None:
                try:
                    click_move(move, self.square_centers)
                    self.events.put(("click_done", move.uci()))
                except Exception as exc:
                    self.events.put(("click_error", str(exc)))

            threading.Thread(target=click_worker, daemon=True).start()
        except Exception as exc:
            self._stop(f"Không thể thực hiện nước gợi ý: {exc}")

    def _process_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "toggle_run":
                    if self.calibrating:
                        self.status_var.set("Đang hiệu chỉnh; hãy hoàn tất hoặc hủy trước.")
                    else:
                        self._toggle_running()
                elif kind == "toggle_window":
                    self._toggle_window()
                elif kind == "global_click":
                    self._accept_calibration_click(payload)
                elif kind == "detection":
                    self._handle_detection(payload)
                elif kind == "scan_error":
                    if self.running:
                        self.status_var.set(f"Quét/nhận diện: {payload}")
                elif kind == "analysis_done":
                    self._handle_analysis_done(payload)
                elif kind == "analysis_error":
                    self._analysis_busy = False
                    if self.running:
                        self._stop(f"Stockfish lỗi: {payload}")
                elif kind == "click_done":
                    if self.running:
                        self.status_var.set(
                            f"Đã gửi hai click cho nước {payload}; đang chờ xác nhận ảnh bàn cờ."
                        )
                elif kind == "click_error":
                    self._stop(f"Lỗi khi click chuột: {payload}")
        except queue.Empty:
            pass

        if self.root.winfo_exists():
            self.root.after(80, self._process_events)

    def _toggle_window(self) -> None:
        try:
            if self.root.state() == "withdrawn":
                self.root.deiconify()
                self.root.lift()
            else:
                self.root.withdraw()
        except tk.TclError:
            pass

    def _on_close(self) -> None:
        self.running = False
        self.stop_event.set()
        self.global_input.stop()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    try:
        from ctypes import windll
        windll.user32.SetProcessDPIAware()
    except (ImportError, AttributeError, OSError):
        pass

    try:
        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except tk.TclError:
        pass

    ChessNguLonApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
