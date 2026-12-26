"""Chess Ngu Lon: screen recognition + Stockfish + two-click move execution."""

from __future__ import annotations

import json
import os
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

import chess

from core.clock_detection import ClockActivityTracker
from core.engine import analyze_best_move
from core.hotkeys import GlobalInput
from core.mouse_clicker import click_move, promotion_coordinate_key
from core.orientation import normalize_board_orientation, player_color_from_orientation
from core.position_sync import match_legal_move_sequence
from core.recognition import Detection, capture_and_recognize, monitor_list

ROOT = Path(__file__).resolve().parent
SETTINGS_FILE = ROOT / "settings.json"
FILES, RANKS = "abcdefgh", "12345678"
SQUARE_ORDER = [f"{file_name}{rank}" for file_name in FILES for rank in RANKS]
MIN_CONFIDENCE = 0.58
DEFAULT_INTERVAL = 0.8
DEFAULT_MAX_THINK = 180.0
DEFAULT_AUTO_TAB_DELAY = 3.0
ORIENTATIONS = ("white", "black")
ORIENTATION_LABELS = {"white": "Trắng ở dưới", "black": "Đen ở dưới"}
PROMOTION_TYPES = {"q": "Hậu", "r": "Xe", "b": "Tượng", "n": "Mã"}
PROMOTION_KEYS = [f"{file_name}_{piece}" for file_name in FILES for piece in PROMOTION_TYPES]
PROMOTION_LABELS = {key: f"Ô cuối {key[0]} → {PROMOTION_TYPES[key[2]]}" for key in PROMOTION_KEYS}


def _clean_point_map(saved: Any, allowed_keys: list[str]) -> dict[str, list[int]]:
    if not isinstance(saved, dict):
        return {}
    return {
        key: [int(saved[key][0]), int(saved[key][1])]
        for key in allowed_keys
        if isinstance(saved.get(key), list)
        and len(saved[key]) == 2
        and all(isinstance(v, (int, float)) for v in saved[key])
    }


def load_square_profiles() -> dict[str, dict[str, list[int]]]:
    try:
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raw = {}
    saved = raw.get("square_centers_by_orientation", {})
    profiles = {
        orientation: _clean_point_map(saved.get(orientation, {}), SQUARE_ORDER)
        for orientation in ORIENTATIONS
    }
    # Migrate the old single-board profile as White-at-bottom calibration.
    if not profiles["white"] and isinstance(raw.get("square_centers"), dict):
        profiles["white"] = _clean_point_map(raw["square_centers"], SQUARE_ORDER)
    return profiles


def load_promotion_profiles() -> dict[str, dict[str, list[int]]]:
    try:
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raw = {}
    saved = raw.get("promotion_centers_by_orientation", {})
    return {
        orientation: _clean_point_map(saved.get(orientation, {}), PROMOTION_KEYS)
        for orientation in ORIENTATIONS
    }




def load_clock_profiles() -> dict[str, dict[str, list[int]]]:
    try:
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raw = {}
    saved = raw.get("clock_regions_by_orientation", {})
    profiles: dict[str, dict[str, list[int]]] = {}
    for orientation in ORIENTATIONS:
        side_data = saved.get(orientation, {}) if isinstance(saved, dict) else {}
        profile: dict[str, list[int]] = {}
        if isinstance(side_data, dict):
            for side in ("w", "b"):
                rect = side_data.get(side)
                if (
                    isinstance(rect, list)
                    and len(rect) == 4
                    and all(isinstance(value, (int, float)) for value in rect)
                ):
                    x1, y1, x2, y2 = map(int, rect)
                    if x2 - x1 >= 12 and y2 - y1 >= 8:
                        profile[side] = [x1, y1, x2, y2]
        profiles[orientation] = profile
    return profiles


def load_auto_tab_delay() -> float:
    try:
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        value = float(raw.get("auto_tab_delay_seconds", DEFAULT_AUTO_TAB_DELAY))
        return max(0.0, min(600.0, value))
    except (OSError, json.JSONDecodeError, AttributeError, TypeError, ValueError):
        return DEFAULT_AUTO_TAB_DELAY


def save_settings(
    square_profiles: dict[str, dict[str, list[int]]],
    promotion_profiles: dict[str, dict[str, list[int]]],
    auto_tab_delay: float,
    clock_profiles: dict[str, dict[str, list[int]]],
) -> None:
    payload = {
        "square_centers_by_orientation": square_profiles,
        "promotion_centers_by_orientation": promotion_profiles,
        "clock_regions_by_orientation": clock_profiles,
        "auto_tab_delay_seconds": max(0.0, min(600.0, float(auto_tab_delay))),
    }
    temporary = SETTINGS_FILE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temporary, SETTINGS_FILE)


def orientation_from_label(label: str) -> str:
    return "black" if "Đen" in label else "white"


def orientation_label(orientation: str) -> str:
    return "Đen ở dưới" if orientation == "black" else "Trắng ở dưới"


def promotion_label(key: str) -> str:
    return f"Ô cuối {key[0]} → {PROMOTION_TYPES[key[2]]}"


def match_observed_move(board: chess.Board, placement: str) -> chess.Move | None:
    """Return a move only when exactly one legal move produces the observed board."""
    matches: list[chess.Move] = []
    for move in list(board.legal_moves):
        candidate = board.copy(stack=True)
        candidate.push(move)
        if candidate.board_fen() == placement:
            matches.append(move)
    return matches[0] if len(matches) == 1 else None


class ChessNguLonApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Chess Ngu Lon — Stockfish Click Assistant")
        root.geometry("1100x850")
        root.minsize(980, 760)

        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.global_input = GlobalInput(self.events)
        self.monitors: list[dict[str, int]] = []
        self.square_profiles = load_square_profiles()
        self.promotion_profiles = load_promotion_profiles()
        self.clock_profiles = load_clock_profiles()
        self._calibration_orientation: str | None = None
        self._clock_calibration_orientation: str | None = None
        self._clock_calibration_side: str | None = None
        self._clock_calibration_points: list[tuple[int, int]] = []
        self._clock_tracker = ClockActivityTracker(required_active_samples=1)
        self._clock_observation_event = threading.Event()
        self._clock_change_counts = {"w": 0, "b": 0}
        self._clock_active_side: str | None = None
        self._centers_before_calibration: dict[str, list[int]] = {}
        self._promotion_calibration_key: str | None = None
        self._promotion_calibration_orientation: str | None = None
        self._auto_tab_timer_id: str | None = None
        self._auto_tab_latched = False
        self._session_orientation: str | None = None
        self._session_player_color: chess.Color | None = None
        self._session_square_centers: dict[str, list[int]] = {}
        self._session_promotion_centers: dict[str, list[int]] = {}
        self._recovery_turn: chess.Color | None = None

        self.monitor_var = tk.StringVar()
        self.first_turn_var = tk.StringVar(value="Tự nhận từ đồng hồ")
        self.clock_orientation_var = tk.StringVar(value=ORIENTATION_LABELS["white"])
        self.clock_side_var = tk.StringVar(value="Đồng hồ Trắng")
        self._current_turn_hint: chess.Color | None = None
        self.calibration_orientation_var = tk.StringVar(value=ORIENTATION_LABELS["white"])
        self.promotion_orientation_var = tk.StringVar(value=ORIENTATION_LABELS["white"])
        self.castling_var = tk.StringVar(value="KQkq")
        self.interval_var = tk.StringVar(value=str(DEFAULT_INTERVAL))
        self.max_think_var = tk.StringVar(value=str(int(DEFAULT_MAX_THINK)))
        self.auto_tab_delay_var = tk.StringVar(value=f"{load_auto_tab_delay():g}")
        self.promotion_choice_var = tk.StringVar(value=PROMOTION_LABELS[PROMOTION_KEYS[0]])
        self.status_var = tk.StringVar(value="Sẵn sàng. Hiệu chỉnh 64 ô trước khi bắt đầu.")
        self.calibration_var = tk.StringVar()
        self.clock_calibration_var = tk.StringVar()
        self.promotion_calibration_var = tk.StringVar()
        self.position_var = tk.StringVar(value="Chưa nhận diện bàn cờ.")
        self.move_var = tk.StringVar(value="Chưa có nước đi.")
        self.think_var = tk.StringVar(value="Thời gian phân tích: —")

        self.running = False
        self.calibrating = False
        self._calibration_index = 0
        self._calibration_armed_after = 0.0
        self.session_id = 0
        self.stop_event = threading.Event()
        self.board: chess.Board | None = None
        self._stable_placement: str | None = None
        self._stable_hits = 0
        self._analysis_busy = False
        self._analyzed_fen: str | None = None
        self._pending_click: dict[str, Any] | None = None
        self._unmatched_placement: str | None = None
        self._unmatched_hits = 0

        self._build_ui()
        self._refresh_monitors()
        self._refresh_calibration_status()
        try:
            self.global_input.start()
        except Exception as exc:
            self.status_var.set(f"Không khởi động được bộ phím/chuột toàn cục: {exc}")

        self.root.after(80, self._process_events)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="CHESS NGU LON", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        ttk.Label(
            outer,
            text="Stockfish chạy nền  •  Nhận diện màn hình  •  Click ô nguồn rồi click ô đích",
        ).pack(anchor="w", pady=(0, 12))

        monitor_box = ttk.LabelFrame(outer, text="1. Màn hình và thiết lập", padding=10)
        monitor_box.pack(fill="x", pady=(0, 10))
        ttk.Label(monitor_box, text="Màn hình:").grid(row=0, column=0, sticky="w")
        self.monitor_combo = ttk.Combobox(
            monitor_box, textvariable=self.monitor_var, state="readonly", width=26
        )
        self.monitor_combo.grid(row=0, column=1, padx=6, sticky="w")
        ttk.Button(monitor_box, text="Làm mới", command=self._refresh_monitors).grid(
            row=0, column=2, padx=(0, 12)
        )
        ttk.Label(monitor_box, text="Quét (giây):").grid(row=0, column=3, sticky="e")
        ttk.Entry(monitor_box, textvariable=self.interval_var, width=7).grid(
            row=0, column=4, padx=5, sticky="w"
        )
        ttk.Label(monitor_box, text="Suy nghĩ tối đa (giây):").grid(
            row=0, column=5, padx=(10, 0), sticky="e"
        )
        ttk.Entry(monitor_box, textvariable=self.max_think_var, width=7).grid(
            row=0, column=6, padx=5, sticky="w"
        )

        ttk.Label(monitor_box, text="Lượt đang đi:").grid(
            row=1, column=0, sticky="w", pady=(9, 0)
        )
        ttk.Combobox(
            monitor_box,
            textvariable=self.first_turn_var,
            values=("Tự nhận từ đồng hồ", "Trắng", "Đen"),
            state="readonly",
            width=20,
        ).grid(row=1, column=1, padx=6, sticky="w", pady=(9, 0))
        ttk.Label(monitor_box, text="Nhập thành:").grid(
            row=1, column=2, sticky="e", pady=(9, 0)
        )
        ttk.Entry(monitor_box, textvariable=self.castling_var, width=9).grid(
            row=1, column=3, padx=5, sticky="w", pady=(9, 0)
        )
        ttk.Label(
            monitor_box,
            text="Quân của bạn: tự nhận theo màu ở cạnh dưới bàn cờ",
        ).grid(row=1, column=4, columnspan=3, sticky="w", pady=(9, 0))
        ttk.Label(monitor_box, text="Tự nhấn Tab sau lỗi (giây):").grid(
            row=2, column=0, sticky="w", pady=(8, 0)
        )
        ttk.Entry(monitor_box, textvariable=self.auto_tab_delay_var, width=8).grid(
            row=2, column=1, padx=6, sticky="w", pady=(8, 0)
        )
        ttk.Label(
            monitor_box,
            text="Một lần cho mỗi lần lỗi xuất hiện; không lặp khi lỗi còn hiển thị.",
        ).grid(row=2, column=2, columnspan=5, sticky="w", pady=(8, 0))

        ttk.Label(
            outer,
            text=(
                "Ứng dụng dùng 64 điểm click để tự khoanh vùng bàn cờ và vùng viền xung quanh; "
                "không cần nhập mã vị trí. Ứng dụng tự đọc quân từ vùng bàn cờ đã khoanh."
            ),
            foreground="#555555",
            wraplength=850,
        ).pack(fill="x", pady=(0, 10))

        calibration_box = ttk.LabelFrame(outer, text="2. Hai bộ tọa độ 64 ô theo hướng bàn", padding=10)
        calibration_box.pack(fill="x", pady=(0, 10))
        row = ttk.Frame(calibration_box)
        row.pack(fill="x")
        ttk.Label(row, text="Hiệu chỉnh bộ:").pack(side="left")
        ttk.Combobox(
            row,
            textvariable=self.calibration_orientation_var,
            values=list(ORIENTATION_LABELS.values()),
            state="readonly",
            width=16,
        ).pack(side="left", padx=6)
        self.calibration_button = ttk.Button(
            row, text="HIỆU CHỈNH 64 Ô", command=self._toggle_calibration
        )
        self.calibration_button.pack(side="left")
        ttk.Label(
            row,
            textvariable=self.calibration_var,
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left", padx=12)
        ttk.Label(
            calibration_box,
            text="Hiệu chỉnh riêng khi Trắng ở dưới và khi Đen ở dưới. Mỗi bộ lần lượt a1, a2, …, a8, b1, …, h8 theo ký hiệu ô trên bàn. Mỗi điểm được lưu ngay sau khi click.",
            foreground="#555555",
            wraplength=850,
        ).pack(anchor="w", pady=(7, 0))

        clock_box = ttk.LabelFrame(outer, text="3. Hiệu chỉnh vùng đồng hồ để tự nhận lượt", padding=10)
        clock_box.pack(fill="x", pady=(0, 10))
        clock_row = ttk.Frame(clock_box)
        clock_row.pack(fill="x")
        ttk.Combobox(
            clock_row,
            textvariable=self.clock_orientation_var,
            values=list(ORIENTATION_LABELS.values()),
            state="readonly",
            width=16,
        ).pack(side="left")
        ttk.Combobox(
            clock_row,
            textvariable=self.clock_side_var,
            values=("Đồng hồ Trắng", "Đồng hồ Đen"),
            state="readonly",
            width=16,
        ).pack(side="left", padx=6)
        self.clock_calibration_button = ttk.Button(
            clock_row,
            text="HIỆU CHỈNH VÙNG ĐỒNG HỒ",
            command=self._toggle_clock_calibration,
        )
        self.clock_calibration_button.pack(side="left", padx=6)
        ttk.Label(
            clock_box,
            textvariable=self.clock_calibration_var,
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            clock_box,
            text="Chọn hướng bàn và màu đồng hồ. Nhấn hiệu chỉnh rồi click góc trên-trái và góc dưới-phải bao quanh phần hiển thị thời gian. Làm riêng cho đồng hồ Trắng và Đen; cần hiệu chỉnh cho mỗi hướng bàn bạn dùng.",
            foreground="#555555",
            wraplength=850,
        ).pack(anchor="w", pady=(5, 0))

        promotion_box = ttk.LabelFrame(outer, text="4. Tọa độ phong cấp theo ô đích (riêng từng hướng)", padding=10)
        promotion_box.pack(fill="x", pady=(0, 10))
        promotion_row = ttk.Frame(promotion_box)
        promotion_row.pack(fill="x")
        self.promotion_orientation_combo = ttk.Combobox(
            promotion_row,
            textvariable=self.promotion_orientation_var,
            values=list(ORIENTATION_LABELS.values()),
            state="readonly",
            width=16,
        )
        self.promotion_orientation_combo.pack(side="left")
        self.promotion_combo = ttk.Combobox(
            promotion_row,
            textvariable=self.promotion_choice_var,
            values=list(PROMOTION_LABELS.values()),
            state="readonly",
            width=22,
        )
        self.promotion_combo.pack(side="left", padx=6)
        self.promotion_calibration_button = ttk.Button(
            promotion_row,
            text="HIỆU CHỈNH MỤC NÀY",
            command=self._toggle_promotion_calibration,
        )
        self.promotion_calibration_button.pack(side="left", padx=8)
        ttk.Label(
            promotion_box,
            textvariable=self.promotion_calibration_var,
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            promotion_box,
            text="Mỗi ô chọn là file đích ở hàng cuối × loại quân. Ví dụ tốt từ b7 ăn sang c8 rồi phong Mã thì dùng mục Ô cuối c → Mã. Trắng ở dưới và Đen ở dưới có bộ tọa độ riêng.",
            foreground="#555555",
            wraplength=850,
        ).pack(anchor="w", pady=(5, 0))

        action_row = ttk.Frame(outer)
        action_row.pack(fill="x", pady=(0, 10))
        self.start_button = ttk.Button(action_row, text="BẮT ĐẦU", command=self._toggle_running)
        self.start_button.pack(side="left")
        ttk.Button(action_row, text="DỪNG", command=self._manual_stop).pack(side="left", padx=8)
        ttk.Label(
            action_row,
            text="Tab: bắt đầu/dừng toàn cục     F8: ẩn/hiện cửa sổ",
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left", padx=12)

        status_box = ttk.LabelFrame(outer, text="5. Trạng thái", padding=12)
        status_box.pack(fill="both", expand=True)
        ttk.Label(
            status_box,
            textvariable=self.status_var,
            font=("Segoe UI", 11, "bold"),
            wraplength=850,
            justify="left",
        ).pack(anchor="w")
        ttk.Separator(status_box).pack(fill="x", pady=9)
        ttk.Label(status_box, textvariable=self.position_var, wraplength=850).pack(
            anchor="w", pady=(0, 8)
        )
        ttk.Label(
            status_box,
            textvariable=self.move_var,
            font=("Segoe UI", 20, "bold"),
            wraplength=850,
        ).pack(anchor="w")
        ttk.Label(status_box, textvariable=self.think_var, wraplength=850).pack(
            anchor="w", pady=(4, 8)
        )
        ttk.Label(
            outer,
            text="F8 chỉ ẩn cửa sổ, không dừng chương trình. Tab vẫn hoạt động khi cửa sổ đang ẩn.",
            foreground="#666666",
        ).pack(anchor="w", pady=(9, 0))

    def _refresh_monitors(self) -> None:
        try:
            self.monitors = monitor_list()
        except Exception as exc:
            self.monitors = []
            self.status_var.set(f"Không liệt kê được màn hình: {exc}")
            return
        names = [
            f"Màn hình {i + 1} — {m['width']}×{m['height']}"
            for i, m in enumerate(self.monitors)
        ]
        self.monitor_combo["values"] = names
        if names and self.monitor_var.get() not in names:
            self.monitor_combo.current(0)
        elif not names:
            self.monitor_var.set("Không tìm thấy màn hình")

    def _selected_monitor_index(self) -> int:
        index = self.monitor_combo.current()
        if index < 0 or index >= len(self.monitors):
            raise ValueError("Hãy chọn một màn hình hợp lệ.")
        return index

    def _save_all_settings(self) -> None:
        try:
            delay = float(self.auto_tab_delay_var.get())
        except (ValueError, AttributeError):
            delay = DEFAULT_AUTO_TAB_DELAY
        save_settings(
            self.square_profiles,
            self.promotion_profiles,
            delay,
            self.clock_profiles,
        )

    def _refresh_calibration_status(self) -> None:
        white_count = sum(s in self.square_profiles["white"] for s in SQUARE_ORDER)
        black_count = sum(s in self.square_profiles["black"] for s in SQUARE_ORDER)
        self.calibration_var.set(
            f"Trắng: {white_count}/64 · Đen: {black_count}/64"
        )
        white_promos = sum(k in self.promotion_profiles["white"] for k in PROMOTION_KEYS)
        black_promos = sum(k in self.promotion_profiles["black"] for k in PROMOTION_KEYS)
        self.promotion_calibration_var.set(
            f"Trắng: {white_promos}/32 · Đen: {black_promos}/32"
        )
        clock_parts = []
        for orientation in ORIENTATIONS:
            white_ready = "✓" if "w" in self.clock_profiles[orientation] else "—"
            black_ready = "✓" if "b" in self.clock_profiles[orientation] else "—"
            clock_parts.append(
                f"{orientation_label(orientation)}: đồng hồ Trắng {white_ready}, Đen {black_ready}"
            )
        self.clock_calibration_var.set(" · ".join(clock_parts))

    def _toggle_calibration(self) -> None:
        if self._clock_calibration_side is not None:
            self.status_var.set("Hãy hoàn tất hoặc hủy hiệu chỉnh đồng hồ trước.")
            return
        if self._promotion_calibration_key is not None:
            self.status_var.set("Hãy hoàn tất hoặc hủy hiệu chỉnh phong cấp trước.")
            return
        if self.calibrating:
            orientation = self._calibration_orientation
            if orientation is not None:
                self.square_profiles[orientation] = self._centers_before_calibration
            self.calibrating = False
            self._calibration_orientation = None
            self.calibration_button.configure(text="HIỆU CHỈNH 64 Ô")
            self._save_all_settings()
            self._refresh_calibration_status()
            self.status_var.set("Đã hủy hiệu chỉnh. Hồ sơ tọa độ trước đó được giữ nguyên.")
            return
        if self.running:
            self._stop(clear_session_color=True)
        if not self.monitors:
            self._refresh_monitors()
        if not self.monitors:
            return
        try:
            self._selected_monitor_index()
        except ValueError as exc:
            messagebox.showerror("Chọn màn hình", str(exc))
            return

        orientation = orientation_from_label(self.calibration_orientation_var.get())
        self._calibration_orientation = orientation
        self._centers_before_calibration = dict(self.square_profiles[orientation])
        self._calibration_index = 0
        self.calibrating = True
        self._calibration_armed_after = time.monotonic() + 0.7
        self.calibration_button.configure(text="HỦY HIỆU CHỈNH")
        self._show_calibration_prompt()

    def _show_calibration_prompt(self) -> None:
        square = SQUARE_ORDER[self._calibration_index]
        orientation = self._calibration_orientation or "white"
        prompt = (
            f"{orientation_label(orientation)} — click tâm ô {square} "
            f"({self._calibration_index + 1}/64)."
        )
        self.status_var.set(prompt)
        self.calibration_var.set(
            f"Đang hiệu chỉnh {orientation_label(orientation)}: "
            f"{self._calibration_index + 1}/64"
        )

    def _accept_calibration_click(self, point: tuple[int, int]) -> None:
        if time.monotonic() < self._calibration_armed_after:
            return

        if self._clock_calibration_side is not None:
            if len(self._clock_calibration_points) == 0:
                self._clock_calibration_points.append(point)
                self._calibration_armed_after = time.monotonic() + 0.1
                self.status_var.set(
                    "Đã nhận góc trên-trái. Bây giờ click góc dưới-phải của vùng đồng hồ."
                )
                return
            x1, y1 = self._clock_calibration_points[0]
            x2, y2 = point
            if x2 <= x1 or y2 <= y1:
                self.status_var.set(
                    "Góc dưới-phải phải nằm bên phải và phía dưới góc trên-trái. "
                    "Click lại góc dưới-phải."
                )
                return
            orientation = self._clock_calibration_orientation
            side = self._clock_calibration_side
            if orientation is None:
                return
            self.clock_profiles[orientation][side] = [x1, y1, x2, y2]
            try:
                self._save_all_settings()
            except OSError as exc:
                self.status_var.set(f"Không lưu được vùng đồng hồ: {exc}")
                return
            self._clock_calibration_orientation = None
            self._clock_calibration_side = None
            self._clock_calibration_points = []
            self.clock_calibration_button.configure(text="HIỆU CHỈNH VÙNG ĐỒNG HỒ")
            self._clock_tracker.reset()
            self._clock_active_side = None
            self._refresh_calibration_status()
            self.status_var.set(
                f"Đã lưu vùng đồng hồ {'Trắng' if side == 'w' else 'Đen'} "
                f"cho {orientation_label(orientation)}."
            )
            return

        if self._promotion_calibration_key is not None:
            orientation = self._promotion_calibration_orientation
            key = self._promotion_calibration_key
            if orientation is None:
                return
            self.promotion_profiles[orientation][key] = [int(point[0]), int(point[1])]
            try:
                self._save_all_settings()
            except OSError as exc:
                self.status_var.set(f"Không lưu được tọa độ {key}: {exc}")
                return
            self._promotion_calibration_key = None
            self._promotion_calibration_orientation = None
            self.promotion_calibration_button.configure(text="HIỆU CHỈNH MỤC NÀY")
            self._refresh_calibration_status()
            self.status_var.set(
                f"Đã lưu {orientation_label(orientation)} — "
                f"{PROMOTION_LABELS[key]} tại {point}."
            )
            return

        if not self.calibrating or self._calibration_orientation is None:
            return
        orientation = self._calibration_orientation
        square = SQUARE_ORDER[self._calibration_index]
        self.square_profiles[orientation][square] = [int(point[0]), int(point[1])]
        try:
            self._save_all_settings()
        except OSError as exc:
            self.status_var.set(f"Không lưu được tọa độ {square}: {exc}")
            return
        self._calibration_index += 1
        self._refresh_calibration_status()

        if self._calibration_index == len(SQUARE_ORDER):
            self.calibrating = False
            self._calibration_orientation = None
            self.calibration_button.configure(text="HIỆU CHỈNH 64 Ô")
            self.status_var.set(
                f"Đã lưu đủ 64 tọa độ cho {orientation_label(orientation)}."
            )
            self._refresh_calibration_status()
        else:
            self._show_calibration_prompt()

    def _toggle_clock_calibration(self) -> None:
        if self.calibrating or self._promotion_calibration_key is not None:
            self.status_var.set("Hãy hoàn tất hoặc hủy hiệu chỉnh khác trước.")
            return
        if self._clock_calibration_side is not None:
            self._clock_calibration_orientation = None
            self._clock_calibration_side = None
            self._clock_calibration_points = []
            self.clock_calibration_button.configure(text="HIỆU CHỈNH VÙNG ĐỒNG HỒ")
            self.status_var.set("Đã hủy hiệu chỉnh vùng đồng hồ.")
            return
        if self.running:
            self._stop(clear_session_color=True)
        if not self.monitors:
            self._refresh_monitors()
        if not self.monitors:
            return

        orientation = orientation_from_label(self.clock_orientation_var.get())
        selected = self.clock_side_var.get()
        side = "w" if "Trắng" in selected else "b"
        self._clock_calibration_orientation = orientation
        self._clock_calibration_side = side
        self._clock_calibration_points = []
        self._calibration_armed_after = time.monotonic() + 0.7
        self.clock_calibration_button.configure(text="HỦY HIỆU CHỈNH")
        self.status_var.set(
            f"{orientation_label(orientation)} — đồng hồ "
            f"{'Trắng' if side == 'w' else 'Đen'}: click góc trên-trái "
            "của vùng hiển thị thời gian."
        )

    def _toggle_promotion_calibration(self) -> None:
        if self._clock_calibration_side is not None:
            self.status_var.set("Hãy hoàn tất hoặc hủy hiệu chỉnh đồng hồ trước.")
            return
        if self.calibrating:
            self.status_var.set("Hãy hoàn tất hoặc hủy hiệu chỉnh 64 ô trước.")
            return
        if self._promotion_calibration_key is not None:
            self._promotion_calibration_key = None
            self._promotion_calibration_orientation = None
            self.promotion_calibration_button.configure(text="HIỆU CHỈNH MỤC NÀY")
            self.status_var.set("Đã hủy hiệu chỉnh phong cấp; tọa độ cũ được giữ nguyên.")
            return
        if self.running:
            self._stop(clear_session_color=True)
        if not self.monitors:
            self._refresh_monitors()
        if not self.monitors:
            return
        orientation = orientation_from_label(self.promotion_orientation_var.get())
        selected_label = self.promotion_choice_var.get().strip()
        key = next((k for k, label in PROMOTION_LABELS.items() if label == selected_label), "")
        if key not in PROMOTION_KEYS:
            return
        self._promotion_calibration_key = key
        self._promotion_calibration_orientation = orientation
        self._calibration_armed_after = time.monotonic() + 0.7
        self.promotion_calibration_button.configure(text="HỦY HIỆU CHỈNH")
        self.status_var.set(
            f"{orientation_label(orientation)} — {PROMOTION_LABELS[key]}: "
            "mở menu phong cấp thử, rồi click đúng vị trí quân cần lưu."
        )

    def _toggle_running(self) -> None:
        if self.running:
            self._stop(clear_session_color=True)
        else:
            self._start(preserve_player_color=False)

    def _manual_stop(self) -> None:
        self._stop(clear_session_color=True)

    def _start(self, preserve_player_color: bool = False) -> None:
        if (
            self.calibrating
            or self._promotion_calibration_key is not None
            or self._clock_calibration_side is not None
        ):
            self.status_var.set("Hãy hoàn tất hoặc hủy hiệu chỉnh trước.")
            return

        missing_by_orientation = {
            orientation: [
                square for square in SQUARE_ORDER
                if square not in self.square_profiles[orientation]
            ]
            for orientation in ORIENTATIONS
        }
        missing = {
            orientation: values
            for orientation, values in missing_by_orientation.items()
            if values
        }
        if missing:
            parts = [
                f"{orientation_label(orientation)} còn thiếu {len(values)} ô"
                for orientation, values in missing.items()
            ]
            messagebox.showwarning(
                "Chưa hiệu chỉnh đủ hai hướng",
                "Cần hiệu chỉnh đủ 64 ô cho cả hai hướng bàn cờ:\n"
                + "\n".join(parts)
                + "\nChọn hướng trong mục 2 rồi hiệu chỉnh từng bộ.",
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
            auto_tab_delay = float(self.auto_tab_delay_var.get())
            if not 0 <= auto_tab_delay <= 600:
                raise ValueError("Thời gian tự nhấn Tab phải nằm trong 0–600 giây.")
            if not 0.25 <= interval <= 10:
                raise ValueError("Chu kỳ quét phải nằm trong 0.25–10 giây.")
            if not 1 <= max_think <= 180:
                raise ValueError("Thời gian Stockfish tối đa phải nằm trong 1–180 giây.")
            castling = self.castling_var.get().strip() or "-"
            if (
                any(ch not in "KQkq-" for ch in castling)
                or len(set(castling)) != len(castling)
                or ("-" in castling and castling != "-")
            ):
                raise ValueError("Quyền nhập thành chỉ được gồm KQkq hoặc dấu -.")
            self._save_all_settings()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Thiết lập chưa hợp lệ", str(exc))
            return

        self._cancel_auto_tab_timer()
        if not preserve_player_color:
            # A manual Tab stop/start is a new session: forget both the player
            # side and the previous turn hint, then detect the board afresh.
            self._session_orientation = None
            self._session_player_color = None
            self._session_square_centers = {}
            self._session_promotion_centers = {}
            self._recovery_turn = None
            self._current_turn_hint = None
            self._clock_tracker.reset()
            self._clock_change_counts = {"w": 0, "b": 0}
            self._clock_active_side = None
        elif self._session_orientation not in ORIENTATIONS or self._session_player_color is None:
            # If no earlier session colour exists, fall back to normal detection.
            self._session_orientation = None
            self._session_player_color = None
            self._session_square_centers = {}
            self._session_promotion_centers = {}
            self._recovery_turn = None
            self._current_turn_hint = None
            self.first_turn_var.set("Tự nhận từ đồng hồ")
            self._clock_tracker.reset()
            self._clock_change_counts = {"w": 0, "b": 0}
            self._clock_active_side = None

        self.session_id += 1
        current_session = self.session_id
        session_stop = threading.Event()
        self.stop_event = session_stop
        if not preserve_player_color:
            self._clock_observation_event.clear()
            if self.first_turn_var.get() == "Tự nhận từ đồng hồ":
                self._clock_observation_event.set()
        self.running = True
        self.board = None
        self._stable_placement = None
        self._stable_hits = 0
        self._analysis_busy = False
        self._analyzed_fen = None
        self._pending_click = None
        self._unmatched_placement = None
        self._unmatched_hits = 0
        self.move_var.set("Đang tìm bàn cờ…")
        self.position_var.set("Đang nhận diện bàn cờ và chờ đồng hồ hoạt động.")
        if self._session_player_color is None:
            self.status_var.set(
                "Đang nhận diện màu quân ở cạnh dưới; sau đó đọc đồng hồ nào đang đếm ngược."
            )
        else:
            player_name = "Trắng" if self._session_player_color == chess.WHITE else "Đen"
            self.status_var.set(
                f"Khôi phục phiên: giữ quân {player_name}; đang đọc đồng hồ để đồng bộ lượt."
            )
        self.start_button.configure(text="ĐANG CHẠY — TAB ĐỂ DỪNG")

        # Pass board and clock rectangles for both orientations. The clock
        # activity tracker identifies whose timer is actually counting down.
        square_profiles = {
            orientation: dict(points)
            for orientation, points in self.square_profiles.items()
        }
        clock_profiles = {
            orientation: dict(points)
            for orientation, points in self.clock_profiles.items()
        }
        self.scan_thread = threading.Thread(
            target=self._scan_loop,
            args=(
                monitor_index,
                interval,
                current_session,
                session_stop,
                square_profiles,
                clock_profiles,
                self._clock_observation_event,
            ),
            daemon=True,
        )
        self.scan_thread.start()

    def _cancel_auto_tab_timer(self) -> None:
        if self._auto_tab_timer_id is not None:
            try:
                self.root.after_cancel(self._auto_tab_timer_id)
            except tk.TclError:
                pass
            self._auto_tab_timer_id = None

    def _schedule_one_shot_tab(self) -> None:
        if self._auto_tab_latched:
            return
        self._auto_tab_latched = True
        try:
            delay = max(0.0, min(600.0, float(self.auto_tab_delay_var.get())))
        except ValueError:
            delay = DEFAULT_AUTO_TAB_DELAY
        token = self.session_id
        self.status_var.set(
            self.status_var.get() + f" Tự nhấn Tab đúng một lần sau {delay:g} giây."
        )

        def fire_once() -> None:
            self._auto_tab_timer_id = None
            if token == self.session_id and not self.running:
                # Queue exactly one copy of the same toggle event as the Tab hotkey.
                self.events.put(("auto_tab_once", token))

        self._auto_tab_timer_id = self.root.after(int(delay * 1000), fire_once)

    def _stop(
        self,
        reason: str | None = None,
        *,
        clear_session_color: bool = False,
    ) -> None:
        if not self.running:
            if clear_session_color:
                self._session_orientation = None
                self._session_player_color = None
                self._session_square_centers = {}
                self._session_promotion_centers = {}
                self._recovery_turn = None
                self._current_turn_hint = None
                self.first_turn_var.set("Tự nhận từ đồng hồ")
            return
        had_pending = self._pending_click is not None
        self.running = False
        self.session_id += 1  # Invalidate results already running in old worker threads.
        self.stop_event.set()
        self._pending_click = None
        self.start_button.configure(text="BẮT ĐẦU")
        if clear_session_color:
            self._clock_observation_event.clear()
            # A manual Tab/Stop ends this session. The next manual start will
            # inspect the bottom side again exactly once.
            self._session_orientation = None
            self._session_player_color = None
            self._session_square_centers = {}
            self._session_promotion_centers = {}
            self._recovery_turn = None
            self._current_turn_hint = None
            self.first_turn_var.set("Tự nhận từ đồng hồ")
        message = reason or "Đã dừng."
        if had_pending and reason is None:
            message += (
                " Nếu nước vừa click đã vào bàn cờ, hãy chọn đúng lượt đang đi rồi chạy lại."
            )
        self.status_var.set(message)
        self.move_var.set("Đã dừng click tự động.")

    def _scan_loop(
        self,
        monitor_index: int,
        interval: float,
        session: int,
        session_stop: threading.Event,
        square_profiles: dict[str, dict[str, list[int]]],
        clock_profiles: dict[str, dict[str, list[int]]],
        clock_observation_event: threading.Event,
    ) -> None:
        while not session_stop.is_set():
            scan_started = time.monotonic()
            try:
                # Clock pixels are sampled only until the initial turn is known.
                # Subsequent turns are derived from legal board-state changes.
                active_clock_regions = (
                    clock_profiles if clock_observation_event.is_set() else None
                )
                detection = capture_and_recognize(
                    monitor_index,
                    square_profiles,
                    active_clock_regions,
                )
                self.events.put(("detection", (session, detection)))
            except Exception as exc:
                self.events.put(("scan_error", (session, str(exc))))

            # Treat the configured interval as a start-to-start scan period;
            # do not add a full extra interval on top of the recognition time.
            remaining = max(0.0, interval - (time.monotonic() - scan_started))
            session_stop.wait(remaining)

    def _handle_detection(self, detection: Detection) -> None:
        if not self.running:
            return
        if detection.confidence is not None and detection.confidence < MIN_CONFIDENCE:
            self.status_var.set(
                f"Độ tin cậy nhận diện thấp ({detection.confidence:.0%}); bỏ qua ảnh này."
            )
            self._stable_placement = None
            self._stable_hits = 0
            return

        if self._session_orientation is None:
            try:
                detected_orientation = normalize_board_orientation(detection.orientation)
            except ValueError:
                self._stop(
                    "Không đọc được hướng bàn cờ để xác định màu quân ở cạnh dưới."
                )
                return

            missing_squares = [
                square for square in SQUARE_ORDER
                if square not in self.square_profiles[detected_orientation]
            ]
            if missing_squares:
                self._stop(
                    f"{orientation_label(detected_orientation)} còn thiếu "
                    f"{len(missing_squares)} tọa độ bàn cờ."
                )
                return

            # Automatic mode requires both clocks to be calibrated for this
            # exact board orientation. A still chess position cannot encode
            # whose turn it is, and board-square highlights proved unreliable.
            if self.first_turn_var.get() == "Tự nhận từ đồng hồ":
                missing_clocks = [
                    name
                    for side, name in (("w", "đồng hồ Trắng"), ("b", "đồng hồ Đen"))
                    if side not in self.clock_profiles.get(detected_orientation, {})
                ]
                if missing_clocks:
                    self._stop(
                        f"Chưa hiệu chỉnh {' và '.join(missing_clocks)} cho "
                        f"{orientation_label(detected_orientation)}. "
                        "Hãy hiệu chỉnh hai vùng đồng hồ ở mục 3 rồi nhấn Tab."
                    )
                    return

        if (
            self.first_turn_var.get() == "Tự nhận từ đồng hồ"
            and self._clock_observation_event.is_set()
            and set((detection.clock_samples or {}).keys()) != {"w", "b"}
        ):
            self._stop(
                "Không chụp được đủ hai vùng đồng hồ đã hiệu chỉnh. "
                "Hãy kiểm tra vùng đồng hồ có nằm trong màn hình được chọn và hiệu chỉnh lại."
            )
            return

        if self._session_orientation is None:
            # Commit the orientation and colour only after the selected clock
            # profile has been validated and both clock crops were captured.
            self._session_orientation = detected_orientation
            self._session_player_color = player_color_from_orientation(detected_orientation)
            self._session_square_centers = dict(
                self.square_profiles[detected_orientation]
            )
            self._session_promotion_centers = dict(
                self.promotion_profiles[detected_orientation]
            )
            player_name = (
                "Trắng" if self._session_player_color == chess.WHITE else "Đen"
            )
            self.status_var.set(
                f"Đã xác nhận bạn là {player_name} từ màu quân tại 64 tọa độ. "
                "Đang xác định lượt đầu từ đồng hồ."
            )

        # The side whose timer is actively changing is the side to move.
        # Ignore the older square-highlight heuristic; it has produced wrong
        # turns on the user's actual board UI.
        if self.first_turn_var.get() == "Tự nhận từ đồng hồ":
            if self._clock_observation_event.is_set():
                active_side, counts = self._clock_tracker.update(
                    detection.clock_samples or {}
                )
                self._clock_change_counts = counts
                if active_side in ("w", "b"):
                    self._clock_active_side = active_side
                    self._current_turn_hint = (
                        chess.WHITE if active_side == "w" else chess.BLACK
                    )
            # Once the initial board exists, keep its turn and derive all later
            # turns from legal piece moves. Never re-read the clocks per move.
        else:
            selected_turn = self.first_turn_var.get()
            self._current_turn_hint = (
                chess.WHITE if selected_turn == "Trắng" else chess.BLACK
            )
            self._clock_active_side = None

        player_name = (
            "Trắng"
            if self._session_player_color == chess.WHITE
            else "Đen"
            if self._session_player_color == chess.BLACK
            else "chưa xác định"
        )
        position_text = (
            f"Vùng bàn: {detection.crop_box} · "
            f"bạn là {player_name} · "
            f"hướng: {detection.orientation_source} · "
            f"độ tin cậy quân: {detection.confidence:.0%}"
            if detection.confidence is not None
            else (
                f"Vùng bàn: {detection.crop_box} · bạn là {player_name} · "
                f"hướng: {detection.orientation_source}"
            )
        )

        if self._clock_active_side in ("w", "b") and self._clock_observation_event.is_set():
            turn_name = "Trắng" if self._clock_active_side == "w" else "Đen"
            position_text += (
                f" · đồng hồ {turn_name} đang chạy lúc khởi động "
                f"(mẫu thay đổi: Trắng {self._clock_change_counts.get('w', 0)}, "
                f"Đen {self._clock_change_counts.get('b', 0)})"
            )
        elif self._clock_active_side in ("w", "b"):
            turn_name = "Trắng" if self._clock_active_side == "w" else "Đen"
            position_text += f" · lượt đầu phiên: {turn_name} (đã đọc đồng hồ một lần)"
        elif (
            self.first_turn_var.get() == "Tự nhận từ đồng hồ"
            and self._clock_observation_event.is_set()
        ):
            position_text += (
                " · đang xác định lượt đầu từ đồng hồ "
                f"(Trắng {self._clock_change_counts.get('w', 0)}, "
                f"Đen {self._clock_change_counts.get('b', 0)})"
            )
        elif self.first_turn_var.get() == "Tự nhận từ đồng hồ":
            position_text += " · đã chốt lượt đầu; lượt sau theo dõi nước đi"
        else:
            turn_name = "Trắng" if self._current_turn_hint == chess.WHITE else "Đen"
            position_text += f" · lượt dự phòng đã chọn: {turn_name}"

        self.position_var.set(position_text)

        # Keep the tracked game state synchronized with the live clock. This
        # corrects a stale turn even when the board piece layout did not change.
        if (
            self.board is not None
            and self._pending_click is None
            and detection.placement == self.board.board_fen()
            and self._current_turn_hint is not None
            and self.board.turn != self._current_turn_hint
        ):
            self.board.turn = self._current_turn_hint
            self._analyzed_fen = None
            turn_name = "Trắng" if self.board.turn == chess.WHITE else "Đen"
            self.status_var.set(
                f"Đồng hồ xác nhận lượt {turn_name}; đã đồng bộ lại trạng thái bàn cờ."
            )
            self._maybe_analyze()

        if detection.placement == self._stable_placement:
            self._stable_hits += 1
        else:
            self._stable_placement = detection.placement
            self._stable_hits = 1

        if self._stable_hits < 2:
            self.status_var.set("Đang xác nhận vị trí bàn cờ và đồng hồ…")
            return
        self._process_stable_position(detection.placement)

    def _initialize_board(self, placement: str) -> None:
        # Piece placement comes from the screenshot. The current side to move
        # comes from the active clock (or an explicit fallback selection).
        if self._recovery_turn is not None:
            requested_turn = self._recovery_turn
            turn_source = "giữ lượt kế tiếp của phiên trước"
        elif self._current_turn_hint is not None:
            requested_turn = self._current_turn_hint
            turn_source = (
                "đồng hồ đang chạy"
                if self._clock_active_side is not None
                else "lựa chọn dự phòng"
            )
        elif self.first_turn_var.get() in ("Trắng", "Đen"):
            requested_turn = (
                chess.WHITE if self.first_turn_var.get() == "Trắng" else chess.BLACK
            )
            turn_source = "lựa chọn dự phòng"
        else:
            self.move_var.set("Đã nhận bàn cờ; đang xác định lượt đi ban đầu…")
            self.status_var.set(
                "Đã nhận diện màu quân và vị trí bàn cờ. "
                "Đang chờ đồng hồ đang chạy để chốt lượt đi ban đầu."
            )
            return

        requested_turn_fen = "w" if requested_turn == chess.WHITE else "b"
        requested_castling = self.castling_var.get().strip() or "-"
        try:
            board = chess.Board(
                f"{placement} {requested_turn_fen} {requested_castling} - 0 1"
            )
        except ValueError as exc:
            self.status_var.set(f"Không tạo được vị trí từ bàn cờ: {exc}")
            return

        notes: list[str] = []
        original_rights = board.castling_xfen()
        board.castling_rights = board.clean_castling_rights()
        effective_rights = board.castling_xfen()
        if effective_rights != original_rights:
            notes.append(
                f"Tự loại quyền nhập thành không còn khả thi: "
                f"{original_rights} → {effective_rights}"
            )
        self.castling_var.set(effective_rights or "-")

        opposing_king = board.king(not board.turn)
        if (
            opposing_king is not None
            and not board.is_check()
            and board.attackers(board.turn, opposing_king)
        ):
            board.turn = not board.turn
            notes.append("Tự sửa lượt theo thế chiếu.")

        if not board.is_valid():
            self.status_var.set(
                "Vị trí quân nhận diện chưa hợp lệ "
                f"(mã kiểm tra {int(board.status())})."
            )
            return

        self.board = board
        self.move_var.set("Đã đồng bộ bàn cờ; đang chuẩn bị phân tích…")
        # The clock is a startup-only signal. After the initial side to move
        # is known, stop sampling it and advance turns from legal board moves.
        self._clock_observation_event.clear()
        self._clock_tracker.reset()
        # A manually selected first-turn fallback is consumed once. After the
        # initial state is established, later turns follow legal board changes.
        self.first_turn_var.set("Tự nhận từ đồng hồ")
        self._current_turn_hint = board.turn
        self._recovery_turn = None
        self._auto_tab_latched = False
        detail = " ".join(notes)
        self.status_var.set(
            "Đã đọc quân trên màn hình; "
            f"lượt {('Trắng' if board.turn == chess.WHITE else 'Đen')} "
            f"({turn_source})."
            + (f" {detail}" if detail else "")
        )
        self._maybe_analyze()

    def _process_stable_position(self, placement: str) -> None:
        if self.board is None:
            self._initialize_board(placement)
            return

        if placement == self.board.board_fen():
            self._unmatched_placement = None
            self._unmatched_hits = 0
            if self._pending_click is not None:
                pending = self._pending_click
                if time.monotonic() - pending["started"] > 9:
                    self._stop(
                        "Không thấy bàn cờ cập nhật sau nước click. "
                        "Đã dừng để tránh click lặp; hãy kiểm tra tọa độ và bàn cờ."
                    )
                else:
                    self.status_var.set("Đã gửi click; đang chờ bàn cờ cập nhật…")
                return
            self._maybe_analyze()
            return

        if (
            self._pending_click is not None
            and placement == self._pending_click["expected"]
        ):
            self.board = self._pending_click["after"]
            self._pending_click = None
            self._unmatched_placement = None
            self._unmatched_hits = 0
            self._current_turn_hint = self.board.turn
            self._analyzed_fen = None
            self.status_var.set("Đã xác nhận nước click trên bàn cờ.")
            self._maybe_analyze()
            return

        # Reconcile against the latest observed position. Two or three plies
        # cover a missed screenshot, an animation frame, or our click followed
        # quickly by the opponent's reply. Do not restart the app for one scan.
        sequence = match_legal_move_sequence(
            self.board,
            placement,
            max_plies=2,
            max_nodes=5000,
        )
        if sequence is not None and sequence:
            applied: list[str] = []
            for move in sequence:
                mover = "Trắng" if self.board.turn == chess.WHITE else "Đen"
                san = self.board.san(move)
                self.board.push(move)
                applied.append(f"{mover}: {san}")

            self._pending_click = None
            self._unmatched_placement = None
            self._unmatched_hits = 0
            self._current_turn_hint = self.board.turn
            self._clock_active_side = None
            self._analyzed_fen = None
            self._auto_tab_latched = False
            self.position_var.set(
                "Đã đồng bộ nước đi: " + " → ".join(applied)
            )
            self._maybe_analyze()
            return

        # A single imperfect recognition is not a lost session. Wait for the
        # same unmatched placement to be seen repeatedly before any recovery.
        if self._unmatched_placement == placement:
            self._unmatched_hits += 1
        else:
            self._unmatched_placement = placement
            self._unmatched_hits = 1

        if self._unmatched_hits < 4:
            self.status_var.set(
                "Ảnh bàn cờ chưa khớp một chuỗi nước hợp lệ; "
                f"đang xác nhận lại ({self._unmatched_hits}/4), chưa dừng."
            )
            return

        self._recovery_turn = (
            self._current_turn_hint
            if self._current_turn_hint is not None
            else self.board.turn
        )
        self._stop(
            "Vị trí bàn cờ vẫn không khớp sau 4 lần nhận diện ổn định. "
            "Đã dừng để tránh click sai; sẽ tự đồng bộ lại một lần."
        )
        self._schedule_one_shot_tab()

    def _maybe_analyze(self) -> None:
        if not self.running or self.board is None or self._pending_click is not None:
            return
        if self._session_player_color is None:
            self.status_var.set("Đang xác định màu quân của bạn từ cạnh dưới bàn cờ…")
            return
        if self.board.turn != self._session_player_color:
            expected = "Trắng" if self.board.turn == chess.WHITE else "Đen"
            mine = "Trắng" if self._session_player_color == chess.WHITE else "Đen"
            self.status_var.set(
                f"Đang chờ {expected} đi xong; quân của bạn là {mine}."
            )
            return
        fen_snapshot = self.board.fen()
        if self._analysis_busy or self._analyzed_fen == fen_snapshot:
            return

        self._analysis_busy = True
        self._analyzed_fen = fen_snapshot
        board_copy = self.board.copy(stack=True)
        session = self.session_id
        analysis_cancel = self.stop_event
        try:
            max_think = float(self.max_think_var.get())
        except ValueError:
            max_think = DEFAULT_MAX_THINK
        self.status_var.set("Đến lượt bạn. Stockfish đang phân tích một nước tốt nhất…")

        def worker() -> None:
            try:
                result = analyze_best_move(
                    board_copy,
                    max_seconds=max_think,
                    cancel_event=analysis_cancel,
                )
                self.events.put(("analysis_done", (session, fen_snapshot, result)))
            except Exception as exc:
                self.events.put(("analysis_error", (session, str(exc))))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_analysis_done(self, session: int, fen: str, result: dict[str, Any]) -> None:
        if session != self.session_id:
            return
        self._analysis_busy = False
        if (
            not self.running
            or self.board is None
            or self.board.fen() != fen
            or self._pending_click is not None
        ):
            self._maybe_analyze()
            return

        try:
            move = chess.Move.from_uci(result["uci"])
            if move not in self.board.legal_moves:
                raise ValueError("Nước Stockfish trả về không còn hợp lệ.")
            if move.promotion is not None:
                required_key = promotion_coordinate_key(move)
                if required_key not in self._session_promotion_centers:
                    self._stop(
                        f"Stockfish chọn {result['san']}, nhưng chưa lưu tọa độ riêng "
                        f"cho {orientation_label(self._session_orientation or 'white')} — "
                        f"{PROMOTION_LABELS[required_key]}. "
                        "Hãy chọn đúng hướng và ô phong cấp để hiệu chỉnh."
                    )
                    return

            after = self.board.copy(stack=True)
            after.push(move)
            source = chess.square_name(move.from_square)
            destination = chess.square_name(move.to_square)
            self._pending_click = {
                "expected": after.board_fen(),
                "after": after,
                "started": time.monotonic(),
                "uci": move.uci(),
            }
            self.move_var.set(f"Nước tốt nhất: {result['san']}  ({source} → {destination})")
            self.think_var.set(
                f"Thời gian tìm kiếm: {result['seconds']:.2f}s · "
                f"độ khó: {result['complexity']:.3f} · depth: {result['depth'] or '—'}"
            )
            if move.promotion is not None:
                promotion_key = promotion_coordinate_key(move)
                self.status_var.set(
                    f"Đang click ô {source}, click ô {destination}, rồi click "
                    f"tọa độ {PROMOTION_LABELS[promotion_key]}."
                )
            else:
                self.status_var.set(
                    f"Đang click ô {source}, chờ ngắn, rồi click ô {destination}."
                )

            cancel_event = self.stop_event

            def click_worker() -> None:
                try:
                    click_move(
                        move,
                        self._session_square_centers,
                        promotion_centers=self._session_promotion_centers,
                        cancel_event=cancel_event,
                    )
                    self.events.put(("click_done", (session, move.uci())))
                except Exception as exc:
                    self.events.put(("click_error", (session, str(exc))))

            threading.Thread(target=click_worker, daemon=True).start()
        except Exception as exc:
            self._stop(f"Không thể thực hiện nước gợi ý: {exc}")

    def _process_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "toggle_run":
                    if self.calibrating or self._promotion_calibration_key is not None:
                        self.status_var.set("Đang hiệu chỉnh; hãy hoàn tất hoặc hủy trước.")
                    else:
                        self._toggle_running()
                elif kind == "toggle_window":
                    self._toggle_window()
                elif kind == "global_click":
                    self._accept_calibration_click(payload)
                elif kind == "auto_tab_once":
                    if payload == self.session_id and not self.running:
                        # Internal recovery retains the already detected side.
                        self._start(preserve_player_color=True)
                elif kind in {
                    "detection", "scan_error", "analysis_done",
                    "analysis_error", "click_done", "click_error",
                }:
                    session = payload[0]
                    if session != self.session_id:
                        continue
                    if kind == "detection":
                        self._handle_detection(payload[1])
                    elif kind == "scan_error":
                        if self.running:
                            self.status_var.set(f"Quét/nhận diện: {payload[1]}")
                    elif kind == "analysis_done":
                        self._handle_analysis_done(session, payload[1], payload[2])
                    elif kind == "analysis_error":
                        self._analysis_busy = False
                        if self.running:
                            self._stop(f"Stockfish lỗi: {payload[1]}")
                    elif kind == "click_done":
                        if self.running:
                            self.status_var.set(
                                f"Đã gửi thao tác click cho {payload[1]}; đang chờ xác nhận bàn cờ."
                            )
                    elif kind == "click_error":
                        if self.running:
                            self._stop(f"Lỗi khi click chuột: {payload[1]}")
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
        self._cancel_auto_tab_timer()
        try:
            self._save_all_settings()
        except (OSError, ValueError):
            pass
        self.running = False
        self.session_id += 1
        self.stop_event.set()
        self.global_input.stop()
        self.root.destroy()


def main() -> None:
    # Set DPI awareness before creating Tk so mouse and screenshot coordinates match.
    try:
        from ctypes import windll
        windll.user32.SetProcessDPIAware()
    except (ImportError, AttributeError, OSError):
        pass
    root = tk.Tk()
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
