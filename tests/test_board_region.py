from core.board_region import infer_board_crop_box


def make_centers(left=200, top=100, square=90, monitor_left=0, monitor_top=0):
    centers = {}
    for file_index, file_name in enumerate("abcdefgh"):
        for rank in range(1, 9):
            x = left + (file_index + 0.5) * square + monitor_left
            y = top + (8 - rank + 0.5) * square + monitor_top
            centers[f"{file_name}{rank}"] = [round(x), round(y)]
    return centers


def test_infers_full_board_and_neighbor_margin():
    centers = make_centers()
    box = infer_board_crop_box(
        (1600, 1000),
        {"left": 0, "top": 0, "width": 1600, "height": 1000},
        centers,
    )
    x1, y1, x2, y2 = box
    assert x1 <= 200
    assert y1 <= 100
    assert x2 >= 920
    assert y2 >= 820
    assert x1 < 200 and y1 < 100


def test_accounts_for_monitor_virtual_desktop_offset():
    monitor = {"left": -1600, "top": 120, "width": 1600, "height": 1000}
    centers = make_centers(monitor_left=monitor["left"], monitor_top=monitor["top"])
    box = infer_board_crop_box((1600, 1000), monitor, centers)
    x1, y1, x2, y2 = box
    assert 180 <= x1 <= 195
    assert 80 <= y1 <= 95
    assert 925 <= x2 <= 940
    assert 825 <= y2 <= 840


def test_rejects_incomplete_calibration():
    centers = make_centers()
    centers.pop("h8")
    try:
        infer_board_crop_box(
            (1600, 1000),
            {"left": 0, "top": 0, "width": 1600, "height": 1000},
            centers,
        )
    except ValueError as exc:
        assert "Thiếu 1 tọa độ" in str(exc)
    else:
        raise AssertionError("Expected incomplete calibration to be rejected")
