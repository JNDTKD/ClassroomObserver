import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from app.autocalib import auto_seats, detect_face_boxes, recognize_seats, seats_from_face_boxes
from app.object_detect import available as seat_model_available
from app.vision import assign_faces_to_seats
from app.vision_parallel import split_seats_for_workers

ROOT = Path(__file__).resolve().parents[1]


def _sample_frame(name: str, at_ms: int = 3000):
    path = ROOT / "assets" / "samples" / name
    if not path.exists():
        return None
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_MSEC, at_ms)
    ok, frame = cap.read()
    cap.release()
    return frame if ok else None


def _face(cx, cy, w=0.05, h=0.09):
    return {"x1": cx - w / 2, "y1": cy - h / 2, "x2": cx + w / 2, "y2": cy + h / 2}


class AutoCalibTests(unittest.TestCase):
    def test_face_grid_becomes_rows_and_seats(self):
        # Two visible rows: 3 faces on the far/top row, 3 on the front/bottom row.
        faces = [_face(x, 0.22) for x in (0.20, 0.50, 0.80)]
        faces += [_face(x, 0.59) for x in (0.25, 0.50, 0.75)]
        seats, grid = seats_from_face_boxes(faces, 1600, 900)
        self.assertEqual(grid["rows"], 2)
        self.assertEqual(grid["cols"], 3)
        self.assertEqual(grid["face_count"], 6)
        self.assertEqual(len(seats), 6)
        # Front/bottom row is row 1; far/top row is row 2.
        self.assertEqual(sorted({s["row"] for s in seats}), [1, 2])
        row1 = [s for s in seats if s["row"] == 1]
        row2 = [s for s in seats if s["row"] == 2]
        self.assertEqual([s["label"] for s in row1], ["1排1座", "1排2座", "1排3座"])
        self.assertEqual([s["label"] for s in row2], ["2排1座", "2排2座", "2排3座"])
        self.assertEqual([s["id"] for s in row1], ["R1S1", "R1S2", "R1S3"])
        self.assertEqual([s["col"] for s in row1], [1, 2, 3])
        self.assertTrue(all(s["x1"] < s["x2"] and s["y1"] < s["y2"] for s in seats))
        self.assertTrue(all(0.0 <= s["x1"] < s["x2"] <= 1.0 and 0.0 <= s["y1"] < s["y2"] <= 1.0 for s in seats))
        # Row 1 (front) should be lower in the image than row 2 (far).
        self.assertGreater(sum(s["y1"] for s in row1) / len(row1), sum(s["y1"] for s in row2) / len(row2))

    def test_face_assignment_is_one_to_one_for_overlapping_seats(self):
        seats = [
            {"id": "R5S1", "x1": 0.74, "y1": 0.10, "x2": 0.86, "y2": 0.27},
            {"id": "R5S2", "x1": 0.79, "y1": 0.14, "x2": 0.91, "y2": 0.30},
            {"id": "R5S3", "x1": 0.81, "y1": 0.11, "x2": 0.93, "y2": 0.23},
        ]
        faces = [
            {"cx": 0.83, "cy": 0.18},
            {"cx": 0.87, "cy": 0.14},
            {"cx": 0.80, "cy": 0.14},
        ]
        mapping = assign_faces_to_seats(seats, faces)
        self.assertEqual(len(mapping), 3)
        self.assertEqual(len({id(v) for v in mapping.values()}), 3)
        # With only one face visible, exactly one seat may claim it.
        one = assign_faces_to_seats(seats, [faces[0]])
        self.assertEqual(len(one), 1)

    def test_parallel_seat_groups_are_balanced_and_complete(self):
        seats = [
            {"id": f"R{r}S{c}", "row": r, "col": c}
            for r in range(1, 5) for c in range(1, 4)
        ]
        groups = split_seats_for_workers(seats, 6, axis="col")
        self.assertEqual(len(groups), 6)
        ids = [s["id"] for g in groups for s in g]
        self.assertEqual(sorted(ids), sorted(s["id"] for s in seats))
        sizes = [len(g) for g in groups]
        self.assertLessEqual(max(sizes) - min(sizes), 1)
        # column-major ordering keeps each group contiguous along columns
        cols = [s["col"] for s in groups[0]]
        self.assertEqual(cols, sorted(cols))

    def test_empty_frame_and_invalid_boxes(self):
        self.assertEqual(seats_from_face_boxes([], 1600, 900)[0], [])
        self.assertEqual(seats_from_face_boxes([{"x1": 0.5, "y1": 0.5, "x2": 0.5, "y2": 0.5}], 1600, 900)[0], [])
        blank = np.zeros((360, 640, 3), dtype=np.uint8)
        self.assertEqual(detect_face_boxes(blank), [])
        seats, meta = auto_seats(blank)
        self.assertEqual(seats, [])
        self.assertEqual(meta["face_count"], 0)

    def test_low_resolution_blurred_face_detection(self):
        frame = _sample_frame("classroom.mp4", 500)
        if frame is None:
            self.skipTest("bundled sample video unavailable")
        small = cv2.resize(frame, (640, 360), interpolation=cv2.INTER_AREA)
        blurred = cv2.GaussianBlur(small, (5, 5), 0)
        faces = detect_face_boxes(blurred)
        self.assertGreaterEqual(len(faces), 2)
        self.assertTrue(all(0.0 <= f["x1"] < f["x2"] <= 1.0 and 0.0 <= f["y1"] < f["y2"] <= 1.0 for f in faces))

    def test_seat_recognition_keeps_adjacent_faces(self):
        """Dense classrooms: distinct faces must not merge into one seat."""
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        faces = [
            {"x1": 0.10, "y1": 0.20, "x2": 0.16, "y2": 0.28, "cx": 0.13, "cy": 0.24, "score": 0.9},
            {"x1": 0.14, "y1": 0.20, "x2": 0.20, "y2": 0.28, "cx": 0.17, "cy": 0.24, "score": 0.9},
            {"x1": 0.18, "y1": 0.20, "x2": 0.24, "y2": 0.28, "cx": 0.21, "cy": 0.24, "score": 0.9},
        ]
        with patch("app.autocalib.detect_face_boxes", return_value=faces), \
                patch("app.autocalib.seat_model_available", return_value=False):
            seats, meta = recognize_seats(frame)
        self.assertEqual(meta["face_count"], 3)
        self.assertEqual(len(seats), 3, seats)

    def test_seat_recognition_adds_people_and_empty_candidates(self):
        if not seat_model_available():
            self.skipTest("seat recognition model not installed (Media-Pack)")
        frame = _sample_frame("classroom_real.mp4", 4000)
        if frame is None:
            self.skipTest("real classroom sample unavailable")
        seats, meta = recognize_seats(frame)
        self.assertGreaterEqual(meta["face_count"], 2)
        self.assertGreaterEqual(meta["person_count"], 1)
        self.assertGreaterEqual(len(seats), meta["face_count"])
        self.assertTrue(meta["seat_model"])
        self.assertGreaterEqual(meta["rows"], 1)
        for seat in seats:
            self.assertLess(seat["x1"], seat["x2"])
            self.assertLess(seat["y1"], seat["y2"])


if __name__ == "__main__":
    unittest.main()
