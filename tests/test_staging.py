"""Spatial placement: front-of-user, panel avoidance, chaperone and floor clamps."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frametop_mcp import chaperone as C  # noqa: E402
from frametop_mcp.staging import infer_placement, resolve_placement  # noqa: E402


def head(x=0, y=1.6, z=0, yaw=0):
    return {"x": x, "y": y, "z": z, "yaw": yaw}


class Staging(unittest.TestCase):
    def test_front_of_user_level_facing(self):
        poly = C.play_area_corners(4, 4)
        got = infer_placement(head(0, 1.7, 0, 0), poly)
        x, y, z = got["xyz"]
        self.assertTrue(got["inferred"])
        self.assertAlmostEqual(got["facing"][0], 0, places=5)
        self.assertAlmostEqual(got["facing"][1], -1, places=5)
        self.assertLess(z, 0)  # ahead is -z when yaw is 0
        self.assertGreaterEqual(abs(z), 0.6)
        self.assertLessEqual(abs(z), 1.1)
        self.assertGreaterEqual(y, C.Y_MIN_DEFAULT)
        self.assertLess(y, 1.7)
        self.assertTrue(got["clear"])

    def test_yaw_left_turns_facing_toward_plus_x(self):
        import math
        poly = C.play_area_corners(6, 6)
        got = infer_placement(head(0, 1.6, 0, math.pi / 2), poly)
        self.assertGreater(got["xyz"][0], 0.5)
        self.assertAlmostEqual(got["xyz"][2], 0, places=1)

    def test_floor_clamp(self):
        poly = C.play_area_corners(4, 4)
        got = infer_placement(head(0, 0.2, 0, 0), poly)
        self.assertGreaterEqual(got["xyz"][1], C.Y_MIN_DEFAULT)
        self.assertTrue(got["clamped_to_floor"])

    def test_chaperone_clamp_when_ahead_is_outside(self):
        poly = C.play_area_corners(1.0, 1.0)
        got = infer_placement(head(0, 1.6, -0.4, 0), poly, ahead=1.1)
        self.assertTrue(got["clamped_to_play_area"])
        x, _, z = got["xyz"]
        self.assertTrue(C.point_in_polygon_xz(x, z, poly))

    def test_panel_in_front_shifts_aside(self):
        poly = C.play_area_corners(6, 6)
        # A 2 m panel standing at (0, 1.5, -0.85), facing +z, filling the ahead point.
        panel = {"x": 0, "y": 1.5, "z": -0.85, "width": 2.0, "height": 1.2,
                 "xx": 1, "xy": 0, "xz": 0, "yx": 0, "yy": 1, "yz": 0, "zx": 0, "zy": 0, "zz": 1}
        blocked = infer_placement(head(0, 1.6, 0, 0), poly, [panel])
        self.assertTrue(blocked["cleared_panels"])
        clear = infer_placement(head(0, 1.6, 0, 0), poly, [])
        self.assertGreater(abs(blocked["xyz"][0] - clear["xyz"][0]), 0.2)

    def test_explicit_xyz_still_clamps(self):
        poly = C.play_area_corners(2, 2)
        got = resolve_placement([0, -1, 0], head(0, 1.6, 0, 0), poly)
        self.assertFalse(got["inferred"])
        self.assertEqual(got["requested"], [0, -1, 0])
        self.assertGreaterEqual(got["xyz"][1], C.Y_MIN_DEFAULT)
        far = resolve_placement([9, 1.2, 9], head(), poly)
        self.assertTrue(far["clamped_to_play_area"])
        self.assertTrue(C.point_in_polygon_xz(far["xyz"][0], far["xyz"][2], poly))

    def test_explicit_inside_is_kept(self):
        poly = C.play_area_corners(4, 4)
        got = resolve_placement([0.4, 1.1, -0.5], head(0, 1.6, 0, 0), poly)
        self.assertFalse(got["inferred"])
        self.assertAlmostEqual(got["xyz"][0], 0.4, places=5)
        self.assertAlmostEqual(got["xyz"][2], -0.5, places=5)
        self.assertFalse(got["clamped_to_play_area"])


if __name__ == "__main__":
    unittest.main()
