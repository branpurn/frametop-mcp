"""SteamVR chaperone_info.vrchap parser and floor-polygon clamps. No headset."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frametop_mcp import chaperone as C  # noqa: E402
from frametop_mcp.playspace import from_file, merge_live  # noqa: E402

# Fixture universes use the same ids as screens/tests/universefix-test.cpp (not a person).
ROOM = 7619347082598966940
GUESS = 4396560858472634643

VRCHAP = {
    "jsonid": "chaperone_info",
    "version": 5,
    "universes": [
        {
            "collision_bounds": [[[-1, 0, -1], [1, 0, -1], [1, 0, 1], [-1, 0, 1]]],
            "collision_bounds_raw": [[[-1.1, 0, -1.1], [1.1, 0, -1.1], [1.1, 0, 1.1], [-1.1, 0, 1.1]]],
            "play_area": [2, 2],
            "seated": {"translation": [0, 0, 0], "yaw": 0},
            "standing": {"translation": [0, 1.60000002, 0], "yaw": 0},
            "time": "Wed Oct 28 20:58:57 2026",
            "universeID": str(GUESS),
        },
        {
            "collision_bounds": [[[-1.55, 0, -1.2], [1.55, 0, -1.2], [1.55, 0, 1.2], [-1.55, 0, 1.2]]],
            "collision_bounds_raw": [[[-1.55, 0, -1.2], [1.55, 0, -1.2], [1.55, 0, 1.2], [-1.55, 0, 1.2]]],
            "play_area": [3.1, 2.4],
            "seated": {"translation": [-0.28, 0.18, 1.01], "yaw": 1.09},
            "standing": {"translation": [-0.37, 1.42, -0.45], "yaw": -1.12},
            "time": "Tue Oct 20 16:46:15 2026",
            "universeID": str(ROOM),
        },
    ],
}


class Chaperone(unittest.TestCase):
    def test_parse_selects_the_room(self):
        parsed = C.parse_vrchap(VRCHAP)
        self.assertTrue(parsed["ok"])
        self.assertEqual(len(parsed["universes"]), 2)
        chosen = C.select_universe(parsed["universes"])
        self.assertEqual(chosen["universe_id"], ROOM)
        self.assertFalse(chosen["temporary"])
        self.assertEqual(chosen["play_area"]["size_x"], 3.1)
        self.assertEqual(chosen["play_area"]["size_z"], 2.4)
        self.assertEqual(len(chosen["corners"]), 4)
        self.assertEqual(len(chosen["collision_bounds_raw"]), 1)
        self.assertEqual(len(chosen["collision_bounds_raw"][0]), 4)
        self.assertIsNotNone(chosen["standing"])
        self.assertAlmostEqual(chosen["standing"]["yaw"], -1.12)

    def test_live_id_picks_the_guessed_universe(self):
        parsed = C.parse_vrchap(json.dumps(VRCHAP))
        chosen = C.select_universe(parsed["universes"], live_id=GUESS)
        self.assertEqual(chosen["universe_id"], GUESS)
        self.assertTrue(chosen["temporary"])

    def test_dummy_universe_is_temporary(self):
        u = C.parse_universe({"universeID": C.DUMMY_UNIVERSE,
                              "standing": {"translation": [1, 1, 1], "yaw": 0.4},
                              "play_area": [2, 2]})
        self.assertTrue(u["temporary"])

    def test_corners_are_the_play_area_rectangle(self):
        c = C.play_area_corners(2, 2)
        xs = sorted(p[0] for p in c)
        zs = sorted(p[2] for p in c)
        self.assertEqual(xs[0], -1)
        self.assertEqual(xs[-1], 1)
        self.assertEqual(zs[0], -1)
        self.assertEqual(zs[-1], 1)
        self.assertTrue(all(p[1] == 0 for p in c))

    def test_point_in_polygon_and_clamp(self):
        poly = C.play_area_corners(2, 2)
        self.assertTrue(C.point_in_polygon_xz(0, 0, poly))
        self.assertFalse(C.point_in_polygon_xz(2, 0, poly))
        x, z, moved = C.clamp_to_polygon(3, 0, poly, margin=0.1)
        self.assertTrue(moved)
        self.assertLess(abs(x), 1.0)
        self.assertTrue(C.point_in_polygon_xz(x, z, poly))
        y, ymoved = C.clamp_y(-0.4)
        self.assertTrue(ymoved)
        self.assertGreaterEqual(y, C.Y_MIN_DEFAULT)
        y, ymoved = C.clamp_y(1.5)
        self.assertFalse(ymoved)

    def test_bad_json_and_missing_file(self):
        self.assertFalse(C.parse_vrchap("{")["ok"])
        self.assertFalse(C.parse_vrchap([])["ok"])
        with tempfile.TemporaryDirectory() as tmp:
            missing = C.load_vrchap(Path(tmp) / "nope.vrchap")
            self.assertEqual(missing["error"], "missing")
            path = Path(tmp) / "chaperone_info.vrchap"
            path.write_text(json.dumps(VRCHAP), encoding="utf-8")
            loaded = C.load_vrchap(path)
            self.assertTrue(loaded["ok"])
            prev = os.environ.get("FT_CHAPERONE_PATH")
            os.environ["FT_CHAPERONE_PATH"] = str(path)
            try:
                got = from_file()
            finally:
                if prev is None:
                    os.environ.pop("FT_CHAPERONE_PATH", None)
                else:
                    os.environ["FT_CHAPERONE_PATH"] = prev
            self.assertTrue(got["ok"])
            self.assertEqual(got["size_x"], 3.1)
            # from_file uses FT_CHAPERONE_PATH / home; exercise merge_live here.
            file_data = {
                "ok": True, "source": "vrchap", "size_x": 3.1, "size_z": 2.4,
                "corners": loaded["universes"][1]["corners"],
                "polygon": loaded["universes"][1]["polygon"],
                "collision_bounds_raw": loaded["universes"][1]["collision_bounds_raw"],
            }
            live = {"ok": True, "size_x": 2.0, "size_z": 1.5, "universe_id": 7}
            merged = merge_live(file_data, live)
            self.assertEqual(merged["source"], "openvr")
            self.assertEqual(merged["size_x"], 2.0)
            self.assertEqual(merged["live_universe_id"], 7)
            self.assertEqual(len(merged["corners"]), 4)
            self.assertIs(merge_live(file_data, None)["source"], "vrchap")

    def test_numeric_universe_id(self):
        parsed = C.parse_vrchap({"jsonid": "chaperone_info", "version": 5, "universes": [
            {"universeID": 5, "play_area": [1, 1],
             "standing": {"translation": [0.2, 1.1, 0], "yaw": 0.3}}
        ]})
        self.assertEqual(parsed["universes"][0]["universe_id"], 5)
        self.assertFalse(parsed["universes"][0]["temporary"])


if __name__ == "__main__":
    unittest.main()
