import numpy as np
from PIL import Image

from core.clock_detection import (
    ClockActivityTracker,
    difference_score,
    sample_clock_regions,
)


def clock_frame(changed_value: int = 0) -> bytes:
    image = np.full((32, 96, 3), 24, dtype=np.uint8)
    # A small digit-shaped area changes; the rest of the inactive clock stays still.
    image[7:25, 25:48, :] = changed_value
    return image.tobytes()


def test_sample_clock_regions_uses_absolute_monitor_coordinates():
    screen = Image.new("RGB", (400, 240), (40, 40, 40))
    regions = {
        "w": [120, 130, 240, 180],
        "b": [260, 130, 380, 180],
    }
    samples = sample_clock_regions(
        screen,
        {"left": 100, "top": 100, "width": 300, "height": 140},
        regions,
    )
    assert set(samples) == {"w", "b"}
    assert len(samples["w"]) == 96 * 32 * 3
    assert len(samples["b"]) == 96 * 32 * 3


def test_sample_clock_regions_ignores_invalid_or_offscreen_rectangles():
    screen = Image.new("RGB", (200, 120), (40, 40, 40))
    samples = sample_clock_regions(
        screen,
        {"left": 0, "top": 0, "width": 200, "height": 120},
        {
            "w": [10, 10, 100, 40],
            "b": [150, 80, 250, 110],
        },
    )
    assert set(samples) == {"w"}


def test_clock_tracker_detects_white_clock_counting():
    tracker = ClockActivityTracker(
        changed_pixel_threshold=0.006,
        required_active_samples=2,
        history_size=4,
    )
    assert tracker.update({"w": clock_frame(0), "b": clock_frame(0)})[0] is None
    assert tracker.update({"w": clock_frame(90), "b": clock_frame(0)})[0] is None
    side, counts = tracker.update({"w": clock_frame(150), "b": clock_frame(0)})
    assert side == "w"
    assert counts["w"] > counts["b"]


def test_clock_tracker_switches_to_black_after_black_clock_starts_changing():
    tracker = ClockActivityTracker(
        changed_pixel_threshold=0.006,
        required_active_samples=2,
        history_size=4,
    )
    tracker.update({"w": clock_frame(0), "b": clock_frame(0)})
    tracker.update({"w": clock_frame(90), "b": clock_frame(0)})
    assert tracker.update({"w": clock_frame(150), "b": clock_frame(0)})[0] == "w"

    # White stops changing; Black starts counting down.
    tracker.update({"w": clock_frame(150), "b": clock_frame(90)})
    side, _ = tracker.update({"w": clock_frame(150), "b": clock_frame(150)})
    if side is None:
        side, _ = tracker.update({"w": clock_frame(150), "b": clock_frame(210)})
    assert side == "b"


def test_difference_score_is_zero_for_identical_clock_samples():
    frame = clock_frame(123)
    assert difference_score(frame, frame) == 0.0



def test_tracker_can_lock_starting_turn_after_one_changed_clock_sample():
    tracker = ClockActivityTracker(
        changed_pixel_threshold=0.006,
        required_active_samples=1,
        history_size=4,
    )
    assert tracker.update({"w": clock_frame(0), "b": clock_frame(0)})[0] is None
    side, _ = tracker.update({"w": clock_frame(90), "b": clock_frame(0)})
    assert side == "w"
