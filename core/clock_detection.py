"""Capture and compare the two chess-clock regions to identify the running side."""

from __future__ import annotations

from collections import deque
from typing import Mapping, Sequence

import numpy as np
from PIL import Image


SAMPLE_SIZE = (96, 32)


def sample_clock_regions(
    screenshot: Image.Image,
    monitor: Mapping[str, int],
    regions: Mapping[str, Sequence[int]],
) -> dict[str, bytes]:
    """Return compact normalized RGB samples for calibrated White/Black clock crops.

    Each region is (left, top, right, bottom) in absolute desktop coordinates.
    """
    monitor_left = int(monitor.get("left", 0))
    monitor_top = int(monitor.get("top", 0))
    monitor_right = monitor_left + int(monitor.get("width", screenshot.width))
    monitor_bottom = monitor_top + int(monitor.get("height", screenshot.height))
    samples: dict[str, bytes] = {}

    for side in ("w", "b"):
        region = regions.get(side)
        if not isinstance(region, (list, tuple)) or len(region) != 4:
            continue
        x1, y1, x2, y2 = map(int, region)
        if x2 - x1 < 12 or y2 - y1 < 8:
            continue
        if (
            x1 < monitor_left
            or y1 < monitor_top
            or x2 > monitor_right
            or y2 > monitor_bottom
        ):
            continue
        crop = screenshot.crop(
            (
                x1 - monitor_left,
                y1 - monitor_top,
                x2 - monitor_left,
                y2 - monitor_top,
            )
        )
        normalized = crop.convert("RGB").resize(SAMPLE_SIZE, Image.Resampling.BILINEAR)
        samples[side] = normalized.tobytes()

    return samples


def difference_score(previous: bytes, current: bytes) -> float:
    """Return the fraction of clock pixels that changed materially (0..1)."""
    if len(previous) != len(current) or not current:
        return 0.0
    before = np.frombuffer(previous, dtype=np.uint8).astype(np.int16)
    after = np.frombuffer(current, dtype=np.uint8).astype(np.int16)
    delta = np.max(np.abs(after - before).reshape(-1, 3), axis=1)
    return float(np.mean(delta >= 24))


class ClockActivityTracker:
    """Identify which calibrated clock is counting down over multiple screen scans."""

    def __init__(
        self,
        *,
        changed_pixel_threshold: float = 0.018,
        required_active_samples: int = 2,
        history_size: int = 5,
    ) -> None:
        self.changed_pixel_threshold = changed_pixel_threshold
        self.required_active_samples = required_active_samples
        self.history_size = history_size
        self.previous: dict[str, bytes] = {}
        self.history = {
            side: deque(maxlen=history_size)
            for side in ("w", "b")
        }

    def reset(self) -> None:
        self.previous.clear()
        for samples in self.history.values():
            samples.clear()

    def update(
        self,
        samples: Mapping[str, bytes],
    ) -> tuple[str | None, dict[str, int]]:
        """Return ('w'/'b'/None, change counts for diagnostics)."""
        counts: dict[str, int] = {}
        for side in ("w", "b"):
            sample = samples.get(side)
            if sample is None:
                counts[side] = sum(self.history[side])
                continue

            previous = self.previous.get(side)
            changed = (
                difference_score(previous, sample) >= self.changed_pixel_threshold
                if previous is not None
                else False
            )
            self.previous[side] = sample
            self.history[side].append(1 if changed else 0)
            counts[side] = sum(self.history[side])

        if not all(side in self.previous for side in ("w", "b")):
            return None, counts

        white_count = counts["w"]
        black_count = counts["b"]
        if (
            white_count >= self.required_active_samples
            and white_count >= black_count + 2
        ):
            return "w", counts
        if (
            black_count >= self.required_active_samples
            and black_count >= white_count + 2
        ):
            return "b", counts
        return None, counts
