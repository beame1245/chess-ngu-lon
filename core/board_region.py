"""Infer the chessboard crop from all 64 saved square-center clicks."""

from __future__ import annotations

from math import ceil, floor, hypot
from typing import Mapping, Sequence

import numpy as np

FILES = "abcdefgh"
RANKS = "12345678"


def infer_board_crop_box(
    image_size: tuple[int, int],
    monitor: Mapping[str, int],
    square_centers: Mapping[str, Sequence[int]],
    *,
    padding_fraction: float = 0.14,
) -> tuple[int, int, int, int]:
    """Return a padded image-local rectangle around the calibrated 8x8 grid.

    A bilinear grid is fitted to all 64 screen points. Extrapolating half a
    square outside the outer centers gives the board edges; a small extra
    margin includes nearby borders and coordinates printed next to the board.
    """
    missing = [
        f"{file_name}{rank}"
        for file_name in FILES
        for rank in RANKS
        if f"{file_name}{rank}" not in square_centers
    ]
    if missing:
        raise ValueError(f"Thiếu {len(missing)} tọa độ hiệu chỉnh; cần đủ 64 ô.")

    monitor_left = int(monitor.get("left", 0))
    monitor_top = int(monitor.get("top", 0))
    image_width, image_height = map(int, image_size)

    features: list[list[float]] = []
    xs: list[float] = []
    ys: list[float] = []
    for file_index, file_name in enumerate(FILES):
        for rank in RANKS:
            global_x, global_y = map(float, square_centers[f"{file_name}{rank}"])
            col = file_index - 3.5
            row = int(rank) - 1 - 3.5
            features.append([1.0, col, row, col * row])
            xs.append(global_x - monitor_left)
            ys.append(global_y - monitor_top)

    design = np.asarray(features, dtype=np.float64)
    x_values = np.asarray(xs, dtype=np.float64)
    y_values = np.asarray(ys, dtype=np.float64)
    x_coeff, *_ = np.linalg.lstsq(design, x_values, rcond=None)
    y_coeff, *_ = np.linalg.lstsq(design, y_values, rcond=None)

    predicted_x = design @ x_coeff
    predicted_y = design @ y_coeff
    residual = float(
        np.sqrt(
            np.mean(
                (predicted_x - x_values) ** 2
                + (predicted_y - y_values) ** 2
            )
        )
    )

    def point(file_position: float, rank_position: float) -> tuple[float, float]:
        col = file_position - 3.5
        row = rank_position - 1.0 - 3.5
        basis = np.asarray([1.0, col, row, col * row], dtype=np.float64)
        return float(basis @ x_coeff), float(basis @ y_coeff)

    # Outer board corners are half a square beyond the outermost centers.
    corners = [
        point(-0.5, 8.0),
        point(7.5, 8.0),
        point(7.5, 0.0),
        point(-0.5, 0.0),
    ]
    center = point(3.5, 4.5)
    file_neighbor = point(4.5, 4.5)
    rank_neighbor = point(3.5, 5.5)
    file_pitch = hypot(
        file_neighbor[0] - center[0], file_neighbor[1] - center[1]
    )
    rank_pitch = hypot(
        rank_neighbor[0] - center[0], rank_neighbor[1] - center[1]
    )
    square_size = (file_pitch + rank_pitch) / 2.0

    if square_size < 8:
        raise ValueError("Tọa độ 64 ô quá sát nhau hoặc không hợp lệ; hãy hiệu chỉnh lại.")
    if residual > square_size * 0.28:
        raise ValueError(
            "64 điểm click không tạo thành lưới bàn cờ đủ đều. "
            "Hãy hiệu chỉnh lại và click chính giữa từng ô."
        )

    padding = max(3, int(square_size * padding_fraction))
    x_min = floor(min(p[0] for p in corners)) - padding
    y_min = floor(min(p[1] for p in corners)) - padding
    x_max = ceil(max(p[0] for p in corners)) + padding
    y_max = ceil(max(p[1] for p in corners)) + padding

    if x_max <= 0 or y_max <= 0 or x_min >= image_width or y_min >= image_height:
        raise ValueError("Các điểm hiệu chỉnh nằm ngoài màn hình đã chọn.")

    x_min = max(0, min(image_width, x_min))
    y_min = max(0, min(image_height, y_min))
    x_max = max(0, min(image_width, x_max))
    y_max = max(0, min(image_height, y_max))

    crop_width = x_max - x_min
    crop_height = y_max - y_min
    if crop_width < 8 * 8 or crop_height < 8 * 8:
        raise ValueError("Vùng bàn cờ suy ra quá nhỏ; hãy kiểm tra lại 64 tọa độ.")

    aspect = crop_width / crop_height
    if not 0.65 <= aspect <= 1.55:
        raise ValueError(
            f"Vùng 64 tọa độ có tỉ lệ {aspect:.2f}, không giống bàn cờ. "
            "Hãy kiểm tra thứ tự click a1 đến h8."
        )
    return x_min, y_min, x_max, y_max
