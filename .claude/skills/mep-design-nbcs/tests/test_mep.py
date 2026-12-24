"""python3 -m unittest discover -s tests   (run from the skill folder)"""
import copy, json, math, shutil, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.dont_write_bytecode = True
import mep

EX = ROOT / "examples" / "office-2f"


class Geometry(unittest.TestCase):
    def test_distances(self):
        self.assertAlmostEqual(mep.seg_seg((0, 0, 0), (4, 0, 0), (2, -1, 1), (2, 1, 1)), 1)
        self.assertAlmostEqual(mep.seg_seg((0, 0, 0), (4, 0, 0), (1, 2, 0), (9, 2, 0)), 2)
        self.assertAlmostEqual(mep.seg_seg((0, 0, 0), (0, 0, 0), (3, 4, 0), (3, 4, 0)), 5)
        self.assertAlmostEqual(mep.seg_box((-5, 3, 0), (5, 3, 0), (-1, -1, -1), (1, 1, 1)), 2, 6)
        self.assertAlmostEqual(mep.seg_box((-5, 0, 0), (5, 0, 0), (-1, -1, -1), (1, 1, 1)), 0, 6)

    def test_gap_is_symmetric_and_signed(self):
        pipe = mep.prims({"shape": "pipe", "dia_mm": 100, "points": [[0, 0, 0], [4, 0, 0]]})[0]
        duct = mep.prims({"shape": "duct", "w_mm": 400, "h_mm": 200, "points": [[2, -2, .2], [2, 2, .2]]})[0]
        self.assertAlmostEqual(mep.gap(pipe, duct), .05, 6)
        self.assertAlmostEqual(mep.gap(duct, pipe), .05, 6)


class Basis(unittest.TestCase):
    def make(self, floors=1, side=(20, 20), height=None, **k):
        rooms = [dict(id=f"o{f}", type="office", floor=f, x0=0, y0=0, x1=side[0], y1=side[1]) for f in range(floors)]
        b = dict(name="t", occupancy="E-I", floors=floors, floor_height=3.6, slab=.15, footprint=[0, 0, *side], rooms=rooms, **k)
        if height:
            b["height"] = height
        return mep.make_basis(b)

    def test_table_7e_bands(self):
        self.assertIsNone(self.make(side=(25, 20))["protection_level"])            # 500
        self.assertEqual(self.make(side=(25.1, 20))["protection_level"], "CL-2")
        self.assertEqual(self.make(side=(50, 20))["protection_level"], "CL-2")     # 1000
        self.assertEqual(self.make(side=(50, 21))["protection_level"], "CL-3")
        self.assertEqual(self.make(side=(150, 20))["protection_level"], "CL-3")    # 3000
        self.assertEqual(self.make(side=(150.5, 20))["protection_level"], "CL-4")
        self.assertEqual(self.make(height=50)["protection_level"], "CL-5")
        self.assertEqual(self.make(ev_parking=True)["protection_level"], "CL-5")
        with self.assertRaises(SystemExit):
            self.make(height=61)

    def test_code_worked_example_cl5(self):
        self.assertEqual(self.make(height=50)["fire"]["demand_lpm"], 4231)          # printed under Table 7K

    def test_mains_and_high_rise(self):
        self.assertEqual(self.make(height=15)["fire"]["main_mm"], 100)
        self.assertEqual(self.make(height=15.1)["fire"]["main_mm"], 150)
        self.assertFalse(self.make(height=23.9)["high_rise"])
        self.assertTrue(self.make(height=24)["high_rise"])

    def test_light_hazard_needs_small_fire_separated_room(self):
        r = dict(x0=0, y0=0, x1=12.6, y1=10)
        self.assertEqual(mep.room_hazard(r), "ordinary")
        self.assertEqual(mep.room_hazard({**r, "fire_separated": True}), "light")
        self.assertEqual(mep.room_hazard({**r, "x1": 12.7, "fire_separated": True}), "ordinary")

    def test_urinals(self):
        self.assertEqual([mep.urinals(n) for n in (6, 7, 20, 21, 45, 46, 70, 71, 100, 200)], [0, 1, 1, 2, 2, 3, 3, 4, 4, 7])


class Example(unittest.TestCase):
    """Break the clean example one way at a time: each fault must be caught."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.dir)
        shutil.copy(EX / "building.json", self.dir)
        shutil.copytree(EX / "design", self.dir / "design")

    def rules(self, disc=None, change=None, building=None):
        if change:
            p = self.dir / "design" / f"{disc}.json"; d = json.loads(p.read_text())
            by = {e["id"]: e for e in d["elements"]}
            r = change(by); d["elements"] = list((r if isinstance(r, dict) else by).values()); p.write_text(json.dumps(d))
        if building:
            p = self.dir / "building.json"; b = json.loads(p.read_text()); building(b); p.write_text(json.dumps(b))
        return {i["rule"] for i in mep.run_check(self.dir)[3] if i["severity"] == "error"}

    def test_clean(self):
        self.assertEqual(self.rules(), set())

    def test_faults(self):
        def put(id, **k): return lambda by: by[id].update(k)
        def drop(*ids): return lambda by: {i: e for i, e in by.items() if i not in ids}
        def new(**e): return lambda by: by.__setitem__(e["id"], e)
        P = lambda by, i: by[i]["props"]
        cases = [
            ("CLASH", "electrical", new(id="x", system="data", type="tray", shape="tray", w_mm=100, h_mm=50, points=[[12, 4.4, 2.85], [14, 4.4, 2.85]])),
            ("CLEARANCE", "electrical", new(id="x", system="data", type="tray", shape="tray", standalone=True, w_mm=100, h_mm=20, points=[[12, 4.4, 2.97], [13, 4.4, 2.97]])),
            ("STRUCTURE", "electrical", new(id="x", system="data", type="tray", shape="tray", w_mm=100, h_mm=50, points=[[15, 1, 3.3], [17, 1, 3.3]])),
            ("SCHEMA", "electrical", new(id="x", system="data", type="tray", shape="pipe", dia_mm=20, points=[[0, 0, 0]])),
            ("SCHEMA", "fire", put("spr-main-0", connects=["spr-corr-0"])),
            ("DISCONNECTED", "fire", drop("spr-main-1")),
            ("NO-SOURCE", "hvac", drop("ex-fan")),
            ("SPR-MISSING", "fire", lambda by: {i: e for i, e in by.items() if not (e["type"] == "sprinkler" and e["at"][0] == 6.75 and e["at"][2] < 3)}),
            ("SPR-SPACING", "fire", drop("spr-0-4", "spr-0-5", "spr-0-6", "spr-0-7")),
            ("SPR-AREA", "fire", drop("spr-0-1", "spr-0-5", "spr-0-9", "spr-0-13")),
            ("SPR-DEFLECTOR", "fire", put("spr-0-0", at=[10, 1.3125, 2.68])),
            ("SPR-CLOSE", "fire", new(id="x", system="sprinkler", type="sprinkler", shape="point", at=[10.5, 1.3125, 2.62])),
            ("SPR-WALL", "fire", put("spr-0-0", at=[10, .05, 2.62])),
            ("MAIN-SIZE", "fire", put("downcomer", dia_mm=80)),
            ("CAPACITY", "fire", lambda by: P(by, "fire-tank").update(litres=50000)),
            ("CAPACITY", "fire", drop("fire_pump-1")),
            ("CAPACITY", "electrical", lambda by: P(by, "main-panel").update(kva=40)),
            ("CAPACITY", "plumbing", lambda by: P(by, "oht").update(litres=1000)),
            ("MISSING", "fire", drop("reel-1")),
            ("MISSING", "electrical", drop("det-office-1")),
            ("DRAIN-SLOPE", "plumbing", lambda by: by["soil-run-1"]["points"].reverse()),
            ("DRAIN-SIZE", "plumbing", put("dr-wc-m-1", dia_mm=75)),
            ("FIXTURES", "plumbing", drop("wc-f2-0", "dr-wc-f2-0")),
            ("OUTDOOR-AIR", "hvac", drop("diff-0-0", "diff-0-1")),
            ("WET-IN-DRY", "plumbing", new(id="x", system="cold_water", type="pipe", shape="pipe", dia_mm=20, points=[[5.6, 7, 3], [7.8, 7, 3]])),
            ("IN-EXIT", "electrical", new(id="x", system="power", type="tray", shape="tray", w_mm=50, h_mm=50, points=[[1, 1, 3], [3, 1, 3]])),
            ("RISER", "plumbing", new(id="x", system="cold_water", type="pipe", shape="pipe", dia_mm=20, points=[[12, 9, .5], [12, 9, 3]])),
            ("BELOW-CEILING", "plumbing", new(id="x", system="cold_water", type="pipe", shape="pipe", dia_mm=20, points=[[12, 9, 2.6], [13, 9, 2.6]])),
            ("COOLING", "cooling", lambda by: P(by, "chiller").pop("cooling_load_kw")),
        ]
        for rule, disc, change in cases:
            with self.subTest(rule=rule):
                shutil.rmtree(self.dir / "design"); shutil.copytree(EX / "design", self.dir / "design")
                self.assertIn(rule, self.rules(disc, change))

    def test_deep_ceiling_void_needs_sprinklers(self):
        self.assertIn("SPR-MISSING", self.rules(building=lambda b: [r.update(ceiling=2.6) for r in b["rooms"] if r.get("ceiling")]))

    def test_bad_buildings_stop(self):
        for change in (lambda b: b.update(occupancy="C-I"), lambda b: b["rooms"].pop(), lambda b: b["rooms"][0].update(x1=4)):
            shutil.copy(EX / "building.json", self.dir)
            with self.assertRaises(SystemExit):
                self.rules(building=change)

    def test_reports_number_up_and_exit_code(self):
        a = ["mep.py", "check", str(self.dir)]
        self.assertEqual([mep.main(a), mep.main(a)], [0, 0])
        self.assertTrue((self.dir / "reports" / "round-2.md").exists())
        self.rules("fire", lambda by: {i: e for i, e in by.items() if i != "reel-0"})
        self.assertEqual(mep.main(a), 1)


if __name__ == "__main__":
    unittest.main()
