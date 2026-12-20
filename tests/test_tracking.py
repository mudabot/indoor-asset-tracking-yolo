from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from tracking.detector import resolve_class_ids
from tracking.run_tracker import parse_source
from tracking.tracker import AssetTracker


NAMES = {0: "person", 56: "chair", 63: "laptop", 73: "book"}


def test_parse_source() -> None:
    assert parse_source("0") == 0
    assert parse_source("2") == 2
    assert parse_source("data/raw_videos/demo.mp4") == "data/raw_videos/demo.mp4"


def test_resolve_class_ids_case_insensitive() -> None:
    assert resolve_class_ids(NAMES, ["Laptop", "CHAIR", "73"]) == [63, 56, 73]
    assert resolve_class_ids(NAMES, []) is None
    assert resolve_class_ids(NAMES, None) is None


def test_resolve_class_ids_raises_on_unknown() -> None:
    with pytest.raises(ValueError, match="laptp"):
        resolve_class_ids(NAMES, ["laptop", "laptp"])


def test_tracker_reset_and_anchor_xy() -> None:
    fake_boxes = MagicMock()
    fake_boxes.xyxy.cpu.return_value.numpy.return_value = np.array([[10.0, 20.0, 50.0, 100.0]])
    fake_boxes.conf.cpu.return_value.numpy.return_value = np.array([0.88])
    fake_boxes.cls.cpu.return_value.numpy.return_value = np.array([63.0])
    fake_boxes.id.cpu.return_value.numpy.return_value = np.array([7.0])
    fake_boxes.__len__.return_value = 1
    fake_res = SimpleNamespace(boxes=fake_boxes)

    fake_subtracker = MagicMock()
    fake_model = MagicMock()
    fake_model.names = NAMES
    fake_model.track.return_value = [fake_res]
    fake_model.predictor = SimpleNamespace(trackers=[fake_subtracker])

    with patch("tracking.tracker.YOLO", return_value=fake_model):
        tracker = AssetTracker(target_classes=["laptop"])
        assets, _ = tracker.track_frame(np.zeros((120, 120, 3), dtype=np.uint8))
        assert len(assets) == 1
        assert assets[0]["track_id"] == 7
        assert assets[0]["anchor_xy"] == {"x": 30.0, "y": 100.0}

        tracker.reset()
        fake_subtracker.reset.assert_called_once()
        assert fake_model.predictor.trackers == []
