#!/usr/bin/env python3
"""MEP design tool: design basis, clash + code checks, 3D viewer. Python stdlib only.

  mep.py basis  PROJECT      write basis.json / print the design basis
  mep.py check  PROJECT      check design/*.json, write reports/round-N.{json,md}; exit 1 if errors
  mep.py view   PROJECT      write view.html (self-contained 3D viewer)

Code values are from SP 7:2026 (NBCS 2026) and IS 15105:2021. See references/codes.md.
Preliminary-design aid. It does not replace a licensed engineer or a Fire NOC.
"""
import json, math, re, sys
from collections import Counter, defaultdict
from pathlib import Path

DISCIPLINES = ["hvac", "cooling", "plumbing", "fire", "electrical"]
DRY_ROOMS = {"elec_room", "shaft_elec", "server"}
SHAFTS = {"shaft_wet", "shaft_hvac", "shaft_elec"}
NO_OCCUPANTS = SHAFTS | {"stair", "lift"}
# who moves when two systems collide: the higher number gives way (project practice, not code)
PRIORITY = {"soil": 0, "waste": 0, "rainwater": 0, "supply_air": 1, "return_air": 1, "exhaust": 1,
            "smoke": 1, "sprinkler": 2, "hydrant": 2, "chw": 3, "refrigerant": 3, "condensate": 1,
            "cold_water": 4, "hot_water": 4, "flushing": 4}
GRAVITY = {"soil", "waste", "rainwater"}
WET = GRAVITY | {"sprinkler", "hydrant", "chw", "condensate", "cold_water", "hot_water", "flushing"}

# NBCS 2026 Part F Table 7K: density l/min/m2, area m2, hose l/min, hoses, pump l/min, pumps, duration range min
TABLE_7K = {"CL-1": (2.25, 84, 50, 2, 379, 1, 30, 60), "CL-2": (4.1, 140, 170, 2, 946, 1, 30, 60),
            "CL-3": (6.1, 230, 285, 3, 1892, 1, 30, 60), "CL-4": (8.1, 230, 285, 3, 2500, 1, 60, 120),
            "CL-5": (12.2, 230, 475, 3, 3785, 1, 60, 120), "CL-6": (16.3, 230, 475, 3, 4731, 1, 60, 120)}
# IS 15105:2021 cl. 8.1, 9.17: density, design area, max m2 per head, max spacing m
HAZARD = {"light": (2.25, 84, 21.0, 4.5), "ordinary": (5.0, 360, 12.0, 4.5), "high": (12.2, 260, 9.0, 3.75)}
# NBCS 2026 Part E Sec 2 Table 24: diameter -> 1 in N at 0.75 m/s, 1 in N at 2.4 m/s
TABLE_24 = {100: (57, 5.6), 150: (100, 9.7), 200: (145, 14), 230: (175, 17), 250: (195, 19), 300: (250, 24.5)}


def die(msg):
    sys.exit("mep.py: " + msg)


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        die(f"{path} not found")
    except json.JSONDecodeError as e:
        die(f"{path} is not valid JSON: {e}")


def area(r):
    return (r["x1"] - r["x0"]) * (r["y1"] - r["y0"])


# ---------------------------------------------------------------- building
def load_building(proj):
    b = load(Path(proj) / "building.json")
    for k in ("name", "occupancy", "floors", "floor_height", "slab", "footprint", "rooms"):
        if k not in b:
            die(f"building.json: missing '{k}'")
    if b["occupancy"] != "E-I":
        die(f"occupancy '{b['occupancy']}' is not coded. Only E-I (business, human occupied) is. "
            "See 'Other occupancies' in references/codes.md; do not reuse the business values.")
    ids = set()
    for r in b["rooms"]:
        for k in ("id", "floor", "type", "x0", "y0", "x1", "y1"):
            if k not in r:
                die(f"building.json: room {r.get('id', '?')} missing '{k}'")
        if r["id"] in ids:
            die(f"building.json: duplicate room id {r['id']}")
        ids.add(r["id"])
        if area(r) <= 0 or not 0 <= r["floor"] < b["floors"]:
            die(f"building.json: room {r['id']} has bad extents or floor")
    x0, y0, x1, y1 = b["footprint"]
    for f in range(b["floors"]):
        rs = [r for r in b["rooms"] if r["floor"] == f]
        for i, r in enumerate(rs):
            for q in rs[i + 1:]:
                if min(r["x1"], q["x1"]) - max(r["x0"], q["x0"]) > 1e-6 and \
                   min(r["y1"], q["y1"]) - max(r["y0"], q["y0"]) > 1e-6:
                    die(f"building.json: rooms {r['id']} and {q['id']} overlap")
        covered = sum(area(r) for r in rs)
        if abs(covered - (x1 - x0) * (y1 - y0)) > 0.02 * (x1 - x0) * (y1 - y0):
            die(f"building.json: rooms on floor {f} cover {covered:.1f} m2 of "
                f"{(x1 - x0) * (y1 - y0):.1f} m2; every part of the floor needs a room")
    b.setdefault("columns", []); b.setdefault("beams", []); b.setdefault("clearance_mm", 25)
    return b


def urinals(n):  # NBCS Part E Sec 2 Table 1 (staff, male)
    for limit, count in ((6, 0), (20, 1), (45, 2), (70, 3), (100, 4)):
        if n <= limit:
            return count
    return 4 + math.ceil((min(n, 200) - 100) * 0.03) + math.ceil(max(0, n - 200) * 0.025)


def room_hazard(r):
    if r.get("hazard"):
        return r["hazard"]
    # IS 15105 cl 5.2.2: light hazard only in fire-separated compartments up to 126 m2, else ordinary
    return "light" if r.get("fire_separated") and area(r) <= 126 else "ordinary"


def make_basis(b):
    x0, y0, x1, y1 = b["footprint"]
    fa = (x1 - x0) * (y1 - y0)
    total = fa * b["floors"]
    h = b.get("height", b["floors"] * b["floor_height"])
    out = {"project": b["name"], "code": "SP 7:2026 (NBCS 2026) + IS codes it refers to",
           "bye_law": b.get("bye_law", "NOT CONFIRMED"), "floor_area_m2": fa, "total_area_m2": total,
           "height_m": round(h, 2), "high_rise": h >= 24, "part_f_applies": h > 15 or fa > 750, "notes": []}
    n = out["notes"].append
    if out["bye_law"] == "NOT CONFIRMED":
        n("State/local bye-law not confirmed. NBCS 2026 is voluntary until adopted; the local fire authority may "
          "still apply NBC 2016 (high-rise from 15 m, tank volumes from its own Table 7).")
    if not out["part_f_applies"]:
        n("Below the Part F cl. 1.2 thresholds for business (15 m height / 750 m2 floor). Table 7E is still used here.")
    # protection level, Table 7E. 'Area' is read as total built-up area (conservative reading).
    if h > 60:
        die("height above 60 m: Table 7E note 4 needs multi-level pumping by hydraulic calculation; not coded")
    req = {"extinguisher": True}
    level = None
    if h > 45:
        level = "CL-5"
    elif h >= 15 or total > 500:
        level = "CL-2" if total <= 1000 else "CL-3" if total <= 3000 else "CL-4"
    if b.get("sprinklered_basement") and (level is None or level < "CL-3"):
        level = "CL-3"; n("Raised to CL-3: sprinklered basement (Table 7E note 1).")
    if b.get("ev_parking"):
        level = "CL-5"; n("Raised to CL-5: EV parking in podium/basement (Table 7E note 2).")
    out["protection_level"] = level
    if level is None:
        n("Up to 500 m2 and up to 15 m: self-certification band; Table 7E lists no fixed system.")
        out["fire"] = None
    else:
        small = level == "CL-2"
        req.update(hose_reel=True, down_comer=small, wet_riser=not small, yard_hydrant=not small,
                   sprinkler=True, detector=True, pa_speaker=True)
        dens, da, hose, nh, pump, npump, tmin, tmax = TABLE_7K[level]
        minutes = b.get("fire_duration_min", tmax)
        if not tmin <= minutes <= tmax:
            die(f"fire_duration_min {minutes} is outside {tmin}-{tmax} for {level} (Table 7K)")
        demand = dens * da + hose * nh
        hz = max((room_hazard(r) for r in b["rooms"] if r["type"] not in NO_OCCUPANTS),
                 key=["light", "ordinary", "high"].index)
        is_flow = HAZARD[hz][0] * HAZARD[hz][1]
        flow = max(demand * 1.2, pump * npump, is_flow)
        out["fire"] = {"demand_lpm": round(demand), "is15105_sprinkler_lpm": round(is_flow), "governing_hazard": hz,
                       "pump_lpm": max(pump, math.ceil(is_flow / 1.4)), "duration_min": minutes,
                       "tank_l": math.ceil(flow * minutes / 1000) * 1000,
                       "main_mm": 100 if h <= 15 else 150,
                       "hydrant_bar": [3.5, 7.0]}
        n("Fire tank = max(Table 7K demand + 20 %, rated pump flow, IS 15105 density x area) x duration. NBCS gives no "
          "tank litres for this case, so this is our reading. Hydraulic calculation governs.")
    out["required"] = req
    out["rooms"] = {}
    for r in b["rooms"]:
        if r["type"] in NO_OCCUPANTS or r.get("sprinkler_exempt"):
            continue
        hz = room_hazard(r)
        out["rooms"][r["id"]] = f"{hz} hazard: max {HAZARD[hz][2]:g} m2 per sprinkler, {HAZARD[hz][3]} m apart"
    pop = math.ceil(fa / 10)  # Part E Sec 1 cl 4.1: offices 1 person per 10 m2
    m = f = math.ceil(pop / 2)
    out["per_floor"] = {
        "people": pop, "outdoor_air_lps": round(2.5 * pop + 0.3 * fa, 1),
        "egress_people": math.ceil(sum(area(r) for r in b["rooms"] if r["floor"] == 0 and r["type"] not in NO_OCCUPANTS) / 7.1),
        "wc_male": math.ceil(m / 25), "wc_female": math.ceil(f / 15), "urinal": urinals(m),
        "basin_male": math.ceil(m / 25), "basin_female": math.ceil(f / 25),
        "drinking_water": math.ceil(pop / 100), "cleaner_sink": 1}
    out["water_lpd"] = {"domestic": 25 * pop * b["floors"], "flushing": 20 * pop * b["floors"],
                        "total": 45 * pop * b["floors"]}
    out["electrical_kw"] = {"lighting": 13 * total / 1000, "power": 0.5 * 55 * total / 1000}
    out["max_compartment_m2"] = 3000 if level else 750
    out["max_travel_m"] = 60 if level else 30
    if fa > out["max_compartment_m2"]:
        n(f"Floor exceeds the {out['max_compartment_m2']} m2 business fire compartment (Part F Table 6): split it.")
    if sum(1 for r in b["rooms"] if r["floor"] == 0 and r["type"] == "stair") < 2:
        n("Single staircase: see Part F cl. 1.2 note 2 (external firefighting-shaft type stair, ventilated lobby). "
          "Confirm with the architect and fire authority.")
    voids = b["floor_height"] - b["slab"]
    if any(r.get("ceiling") and voids - r["ceiling"] > 0.8 for r in b["rooms"]) and level:
        n("Some false-ceiling voids exceed 800 mm: sprinklers are needed inside the void too (Part F cl. 5.1.3 c).")
    return out


# ---------------------------------------------------------------- geometry
class Prim:
    """One convex piece of an element: capsule (a, b, r) or axis-aligned box (lo, hi)."""
    __slots__ = ("el", "a", "b", "r", "lo", "hi", "box")

    def __init__(self, el, a=None, b=None, r=0.0, lo=None, hi=None):
        self.el, self.a, self.b, self.r, self.box = el, a, b, r, lo is not None
        self.lo = lo or tuple(min(p, q) - r for p, q in zip(a, b))
        self.hi = hi or tuple(max(p, q) + r for p, q in zip(a, b))


def seg_seg(p1, q1, p2, q2):
    d1 = [b - a for a, b in zip(p1, q1)]; d2 = [b - a for a, b in zip(p2, q2)]
    r = [a - b for a, b in zip(p1, p2)]
    dot = lambda u, v: sum(i * j for i, j in zip(u, v))
    a, e, f = dot(d1, d1), dot(d2, d2), dot(d2, r)
    cl = lambda v: max(0.0, min(1.0, v))
    if a < 1e-12 and e < 1e-12:
        s = t = 0.0
    elif a < 1e-12:
        s, t = 0.0, cl(f / e)
    else:
        c = dot(d1, r)
        if e < 1e-12:
            t, s = 0.0, cl(-c / a)
        else:
            bb = dot(d1, d2); den = a * e - bb * bb
            s = cl((bb * f - c * e) / den) if den > 1e-12 else 0.0
            t = (bb * s + f) / e
            if t < 0:
                t, s = 0.0, cl(-c / a)
            elif t > 1:
                t, s = 1.0, cl((bb - c) / a)
    return math.dist([p + s * d for p, d in zip(p1, d1)], [p + t * d for p, d in zip(p2, d2)])


def seg_box(p, q, lo, hi):
    def dist(t):
        s = 0.0
        for i in range(3):
            v = p[i] + t * (q[i] - p[i])
            d = max(lo[i] - v, 0.0, v - hi[i])
            s += d * d
        return math.sqrt(s)
    a, b = 0.0, 1.0  # distance to a convex set is convex along a line
    for _ in range(60):
        m1, m2 = a + (b - a) / 3, b - (b - a) / 3
        if dist(m1) <= dist(m2):
            b = m2
        else:
            a = m1
    return min(dist(a), dist(b), dist(0.0), dist(1.0))


def gap(p, q):
    if p.box and q.box:
        d = [max(p.lo[i] - q.hi[i], q.lo[i] - p.hi[i]) for i in range(3)]
        return math.sqrt(sum(max(x, 0) ** 2 for x in d)) if max(d) > 0 else max(d)
    if p.box:
        p, q = q, p
    if q.box:
        return seg_box(p.a, p.b, q.lo, q.hi) - p.r
    return seg_seg(p.a, p.b, q.a, q.b) - p.r - q.r


def prims(el):
    ins = el.get("insulation_mm", 0) / 1000
    s = el["shape"]
    if s == "point":
        return [Prim(el, tuple(el["at"]), tuple(el["at"]), 0.02)]
    if s == "box":
        c, z = el["at"], el["size"]
        return [Prim(el, lo=tuple(c[i] - z[i] / 2 for i in range(3)), hi=tuple(c[i] + z[i] / 2 for i in range(3)))]
    out = []
    for a, b in zip(el["points"], el["points"][1:]):
        if s == "pipe":
            out.append(Prim(el, tuple(a), tuple(b), el["dia_mm"] / 2000 + ins))
            continue
        w, h = el["w_mm"] / 2000 + ins, el["h_mm"] / 2000 + ins
        ax = max(range(3), key=lambda i: abs(b[i] - a[i]))
        half = {0: (0, w, h), 1: (w, 0, h), 2: (w, h, 0)}[ax]
        out.append(Prim(el, lo=tuple(min(a[i], b[i]) - half[i] for i in range(3)),
                        hi=tuple(max(a[i], b[i]) + half[i] for i in range(3))))
    return out


def near_pairs(ps, margin):
    ps = sorted(ps, key=lambda p: p.lo[0])
    live = []
    for p in ps:
        live = [q for q in live if q.hi[0] + margin >= p.lo[0]]
        for q in live:
            if all(q.lo[i] - margin <= p.hi[i] and p.lo[i] - margin <= q.hi[i] for i in (1, 2)):
                yield q, p
        live.append(p)


# ---------------------------------------------------------------- checks
class Check:
    def __init__(self, b, basis, els):
        self.b, self.basis, self.els, self.issues = b, basis, els, []
        self.H, self.slab = b["floor_height"], b["slab"]
        self.by_type = defaultdict(list)
        for e in els:
            self.by_type[e["type"]].append(e)

    def add(self, rule, sev, owner, msg, ids=(), clause="", at=None):
        self.issues.append({"rule": rule, "severity": sev, "fix_owner": owner, "message": msg, "elements": list(ids),
                            "clause": clause, "at": [round(v, 2) for v in at] if at else None})

    def room_at(self, x, y, f):
        for r in self.b["rooms"]:
            if r["floor"] == f and r["x0"] - 1e-9 <= x <= r["x1"] + 1e-9 and r["y0"] - 1e-9 <= y <= r["y1"] + 1e-9:
                return r

    def floor_of(self, z):
        return math.floor(z / self.H + 1e-9)

    def on_floor(self, kind, f):
        return [e for e in self.by_type[kind] if e["shape"] in ("point", "box") and self.floor_of(e["at"][2]) == f]

    def run(self):
        self.geometry = [p for e in self.els for p in prims(e)]
        for step in (self.clashes, self.structure, self.connectivity, self.zones, self.drains, self.sprinklers,
                     self.fire_systems, self.sanitary, self.air, self.power, self.cooling, self.egress):
            step()
        return self.issues

    def clashes(self):
        cl = self.b["clearance_mm"] / 1000
        worst = {}
        for p, q in near_pairs(self.geometry, cl):
            a, b = p.el, q.el
            if a is b or a["system"] == b["system"]:
                continue
            if b["id"] in a.get("connects", ()) or a["id"] in b.get("connects", ()):
                continue
            g = gap(p, q)
            if g < cl - 1e-6:
                k = tuple(sorted((a["id"], b["id"])))
                if k not in worst or g < worst[k][0]:
                    worst[k] = (g, p, q)
        for (g, p, q) in worst.values():
            a, b = p.el, q.el
            loser = max((a, b), key=lambda e: (PRIORITY.get(e["system"], 5), e["id"]))
            at = [(max(p.lo[i], q.lo[i]) + min(p.hi[i], q.hi[i])) / 2 for i in range(3)]
            hard = g <= 0
            self.add("CLASH" if hard else "CLEARANCE", "error", loser["discipline"],
                     f"{a['id']} ({a['system']}) and {b['id']} ({b['system']}) " +
                     ("intersect" if hard else f"are {g * 1000:.0f} mm apart, need {cl * 1000:.0f} mm"),
                     (a["id"], b["id"]), "Project coordination clearance", at)

    def structure(self):
        st = []
        for f in range(self.b["floors"]):
            z = f * self.H
            for i, c in enumerate(self.b["columns"]):
                st.append(Prim({"id": f"column {i + 1} floor {f}"}, lo=(c["x"] - c["w"] / 2, c["y"] - c["d"] / 2, z),
                               hi=(c["x"] + c["w"] / 2, c["y"] + c["d"] / 2, z + self.H)))
            for i, c in enumerate(self.b["beams"]):
                st.append(Prim({"id": f"beam {i + 1} floor {f}"}, lo=(c["x0"], c["y0"], z + self.H - self.slab - c["depth"]),
                               hi=(c["x1"], c["y1"], z + self.H - self.slab)))
        names = {id(s.el) for s in st}
        seen = set()
        for p, q in near_pairs(self.geometry + st, 0):
            if (id(p.el) in names) == (id(q.el) in names):
                continue
            s, e = (p, q) if id(p.el) in names else (q, p)
            if gap(p, q) < -1e-6 and (s.el["id"], e.el["id"]) not in seen:
                seen.add((s.el["id"], e.el["id"]))
                self.add("STRUCTURE", "error", e.el["discipline"], f"{e.el['id']} cuts through {s.el['id']}",
                         (e.el["id"],), "Structure is fixed: reroute, do not core beams or columns", s.lo)

    def connectivity(self):
        groups = defaultdict(list)
        for p in self.geometry:
            if not p.el.get("standalone"):
                groups[p.el["system"]].append(p)
        for system, ps in groups.items():
            parent = {p.el["id"]: p.el["id"] for p in ps}

            def find(i):
                while parent[i] != i:
                    parent[i] = parent[parent[i]]; i = parent[i]
                return i
            for p, q in near_pairs(ps, 0.03):
                if p.el is not q.el and gap(p, q) <= 0.03:
                    parent[find(p.el["id"])] = find(q.el["id"])
            owner = ps[0].el["discipline"]
            roots = {find(p.el["id"]) for p in ps if p.el.get("role") == "source"}
            if not roots:
                self.add("NO-SOURCE", "error", owner, f"system '{system}' has no element with role 'source' "
                         "(tank, AHU, panel; for drainage the discharge point)", (), "Continuity")
                continue
            loose = sorted({p.el["id"] for p in ps if find(p.el["id"]) not in roots})
            if loose:
                self.add("DISCONNECTED", "error", owner, f"system '{system}': {len(loose)} element(s) not connected to the source",
                         loose[:40], "Continuity")

    def zones(self):
        x0, y0, x1, y1 = self.b["footprint"]
        top = self.b["floors"] * self.H
        for e in self.els:
            if e["shape"] in ("point", "box"):
                x, y, z = e["at"]; f = self.floor_of(z)
                r = self.room_at(x, y, f) if 0 <= f < self.b["floors"] else None
                if r and r["type"] in DRY_ROOMS and e["system"] in WET:
                    self.add("WET-IN-DRY", "error", e["discipline"], f"{e['id']} is a wet item in {r['id']}", (e["id"],),
                             "NBCS Part F 5.1.3(m)", e["at"])
                continue
            found = set()
            ps = prims(e)
            for (a, b), p in zip(zip(e["points"], e["points"][1:]), ps):
                L = math.dist(a, b)
                vertical = abs(b[2] - a[2]) > 0.7 * L
                hz = (p.hi[2] - p.lo[2]) / 2 if p.box else p.r
                k = max(1, math.ceil(L / 0.25))
                for i in range(k + 1):
                    x, y, z = (a[j] + (b[j] - a[j]) * i / k for j in range(3))
                    if z < 0 or z >= top:
                        continue
                    if not (x0 <= x <= x1 and y0 <= y <= y1):
                        found.add(("OUTSIDE", "outside the building footprint", "Building geometry", (x, y, z))); continue
                    f = self.floor_of(z); r = self.room_at(x, y, f)
                    if r is None:
                        continue
                    t = r["type"]
                    if t in DRY_ROOMS and e["system"] in WET:
                        found.add(("WET-IN-DRY", f"wet pipe in {r['id']}", "NBCS Part F 5.1.3(m)", (x, y, z)))
                    if t in ("stair", "lift"):
                        found.add(("IN-EXIT", f"runs through {r['id']}", "NBCS Part F 3.5.7.3.1 (ducts); all services by project practice", (x, y, z)))
                    if t in SHAFTS:
                        if (t == "shaft_elec") != (e["discipline"] == "electrical"):
                            found.add(("SHAFT", f"wrong shaft {r['id']}", "Keep electrical and other services in separate shafts", (x, y, z)))
                        continue
                    if vertical:
                        if not e.get("drop"):
                            found.add(("RISER", f"vertical run in {r['id']} outside a shaft (set drop:true only for a local drop)",
                                       "Project practice", (x, y, z)))
                        elif L > self.H + 0.5:
                            found.add(("RISER", "a drop longer than one floor is a riser: use a shaft", "Project practice", (x, y, z)))
                        continue
                    rel = z - f * self.H
                    low = r.get("ceiling") or self.b.get("min_headroom", 2.4)
                    if rel - hz < low - 1e-6:
                        found.add(("BELOW-CEILING", f"{(low - rel + hz) * 1000:.0f} mm below ceiling/headroom {low} m in {r['id']}",
                                   "Building geometry", (x, y, z)))
                    if rel + hz > self.H - self.slab + 1e-6:
                        found.add(("IN-SLAB", f"horizontal run inside the slab over {r['id']}", "Building geometry", (x, y, z)))
            done = set()
            for rule, msg, clause, at in sorted(found, key=str):
                if (rule, msg.split(" in ")[-1]) not in done:
                    done.add((rule, msg.split(" in ")[-1]))
                    self.add(rule, "error", e["discipline"], f"{e['id']}: {msg}", (e["id"],), clause, at)

    def drains(self):
        for e in self.els:
            if e["system"] not in GRAVITY or e["shape"] != "pipe":
                continue
            d = e["dia_mm"]
            if e["system"] == "soil" and d < 100:
                self.add("DRAIN-SIZE", "error", "plumbing", f"{e['id']}: {d} mm soil pipe, use at least 100 mm", (e["id"],),
                         "NBCS Part E Sec 2 Table 24 note")
            known = [k for k in TABLE_24 if k <= d]
            flat, steep = TABLE_24[max(known)] if known else (50, 5.6)  # <100 mm waste: 1 in 50 is project practice
            for a, b in zip(e["points"], e["points"][1:]):
                run, fall = math.dist(a[:2], b[:2]), a[2] - b[2]
                if run < 0.05:
                    if fall < 0 and not e.get("vent"):
                        self.add("DRAIN-SLOPE", "error", "plumbing", f"{e['id']}: list points in flow direction (downhill)", (e["id"],), "Schema", a)
                    continue
                if fall / run < 1 / flat - 1e-6:
                    self.add("DRAIN-SLOPE", "error", "plumbing", f"{e['id']}: slope " +
                             (f"1 in {run / fall:.0f}" if fall > 1e-9 else "flat or uphill") + f", need 1 in {flat} or steeper",
                             (e["id"],), "NBCS Part E Sec 2 Table 24 (0.75 m/s)", a)
                elif fall / run > 1 / steep + 1e-6:
                    self.add("DRAIN-SLOPE", "warning", "plumbing", f"{e['id']}: slope 1 in {run / fall:.1f} is steeper than 1 in {steep}",
                             (e["id"],), "NBCS Part E Sec 2 Table 24 (2.4 m/s)", a)

    def sprinklers(self):
        if not self.basis["required"].get("sprinkler"):
            return
        ref = "IS 15105:2021 cl. "
        for r in self.b["rooms"]:
            if r["type"] in NO_OCCUPANTS:
                continue
            z0 = r["floor"] * self.H
            here = [e for e in self.by_type["sprinkler"] if self.floor_of(e["at"][2]) == r["floor"]
                    and r["x0"] <= e["at"][0] <= r["x1"] and r["y0"] <= e["at"][1] <= r["y1"]]
            if r.get("sprinkler_exempt"):
                if r["type"] not in DRY_ROOMS:
                    self.add("SPR-EXEMPT", "warning", "fire", f"{r['id']} exempt: '{r['sprinkler_exempt']}'. Confirm with the fire authority", (),
                             "NBCS Part F 5.1.3(b),(d)")
                continue
            ceil = r.get("ceiling") or self.H - self.slab
            layers = [("room", [e for e in here if not e.get("void")], ceil)]
            if r.get("ceiling") and self.H - self.slab - r["ceiling"] > 0.8 + 1e-9:
                layers.append(("ceiling void", [e for e in here if e.get("void")], self.H - self.slab))
            _, _, amax, smax = HAZARD[room_hazard(r)]
            mid = [(r["x0"] + r["x1"]) / 2, (r["y0"] + r["y1"]) / 2, z0 + ceil]
            for label, heads, zc in layers:
                ids = [e["id"] for e in heads]
                if not heads:
                    self.add("SPR-MISSING", "error", "fire", f"{r['id']} ({label}): no sprinkler", (),
                             "NBCS Part F Table 7E, 5.1.3" + ("(c)" if label != "room" else "(a)"), mid)
                    continue
                for e in heads:
                    d = z0 + zc - e["at"][2]
                    if not 0.075 - 1e-6 <= d <= 0.45 + 1e-6:
                        self.add("SPR-DEFLECTOR", "error", "fire", f"{e['id']}: deflector {d * 1000:.0f} mm below ceiling, need 75-450",
                                 (e["id"],), ref + "9.17.6 Table 8 (non-combustible)", e["at"])
                    w = min(e["at"][0] - r["x0"], r["x1"] - e["at"][0], e["at"][1] - r["y0"], r["y1"] - e["at"][1])
                    if w < 0.1 - 1e-6:
                        self.add("SPR-WALL", "error", "fire", f"{e['id']}: {w * 1000:.0f} mm from wall, need 100", (e["id"],), ref + "9.17.5", e["at"])
                for i, e in enumerate(heads):
                    for q in heads[i + 1:]:
                        d = math.dist(e["at"][:2], q["at"][:2])
                        if d < 1.8 - 1e-6:
                            self.add("SPR-CLOSE", "error", "fire", f"{e['id']} and {q['id']} are {d:.2f} m apart, need 1.8", (e["id"], q["id"]), ref + "9.17.3", e["at"])
                S, L = min((self.spacing(heads, r, ax) for ax in (0, 1)), key=lambda t: (max(t) > smax, t[0] * t[1]))
                if max(S, L) > smax + 1e-6:
                    self.add("SPR-SPACING", "error", "fire", f"{r['id']} ({label}): spacing {S:.2f} x {L:.2f} m (or twice wall distance), max {smax}", ids,
                             ref + "9.17.2, 9.17.4", mid)
                if S * L > amax + 1e-6:
                    self.add("SPR-AREA", "error", "fire", f"{r['id']} ({label}): {S * L:.1f} m2 per sprinkler, max {amax:g} ({room_hazard(r)} hazard)", ids,
                             ref + "9.4.1, 9.17.1", mid)

    @staticmethod
    def spacing(heads, r, ax):
        """IS 15105 cl 9.4.1: S along the range pipe, L between range pipes, each vs twice the wall distance."""
        o = 1 - ax; lo, hi = ("x0", "y0")[ax], ("x1", "y1")[ax]; lo2, hi2 = ("x0", "y0")[o], ("x1", "y1")[o]
        rows = []
        for e in sorted(heads, key=lambda e: e["at"][o]):
            if rows and abs(rows[-1][0] - e["at"][o]) <= 0.05:
                rows[-1][1].append(e["at"][ax])
            else:
                rows.append([e["at"][o], [e["at"][ax]]])
        S = 0
        for _, v in rows:
            v.sort()
            S = max([S, 2 * (v[0] - r[lo]), 2 * (r[hi] - v[-1])] + [b - a for a, b in zip(v, v[1:])])
        c = [w for w, _ in rows]
        return S, max([2 * (c[0] - r[lo2]), 2 * (r[hi2] - c[-1])] + [b - a for a, b in zip(c, c[1:])])

    def need_total(self, kind, prop, need, owner, clause, unit):
        have = sum(e.get("props", {}).get(prop, 0) for e in self.by_type[kind])
        if have + 1e-6 < need:
            self.add("CAPACITY", "error", owner, f"{kind}: {have:g} {unit} provided, {need:g} needed", [e["id"] for e in self.by_type[kind]], clause)

    def fire_systems(self):
        req = self.basis["required"]; T = "NBCS Part F Table 7E"
        floors = range(self.b["floors"])
        for kind in ("extinguisher", "hose_reel", "pa_speaker"):
            if req.get(kind):
                owner = "electrical" if kind == "pa_speaker" else "fire"
                for f in floors:
                    if not self.on_floor(kind, f):
                        self.add("MISSING", "error", owner, f"no {kind} on floor {f}", (), T)
        if req.get("detector"):
            for r in self.b["rooms"]:
                if r["type"] in SHAFTS | {"lift"}:
                    continue
                if not any(self.room_at(e["at"][0], e["at"][1], r["floor"]) is r for e in self.on_floor("detector", r["floor"])):
                    self.add("MISSING", "error", "electrical", f"no detector in {r['id']}", (), T + "; layout per IS 2189:2026 (spacing not checked here)")
        if req.get("yard_hydrant") and not self.by_type["yard_hydrant"]:
            self.add("MISSING", "error", "fire", "no yard_hydrant", (), T)
        fire = self.basis["fire"]
        if not fire:
            return
        main = "wet_riser" if req["wet_riser"] else "down_comer"
        if not self.by_type[main]:
            self.add("MISSING", "error", "fire", f"no {main}", (), T)
        for e in self.by_type[main]:
            if e.get("dia_mm", 0) < fire["main_mm"]:
                self.add("MAIN-SIZE", "error", "fire", f"{e['id']}: {e.get('dia_mm')} mm, need {fire['main_mm']}", (e["id"],), "NBCS Part F Table 8")
        for f in floors:
            valves = self.on_floor("landing_valve", f)
            stairs = [r for r in self.b["rooms"] if r["floor"] == f and r["type"] == "stair"]
            if not valves:
                self.add("MISSING", "error", "fire", f"no landing_valve on floor {f}", (), "NBCS Part F 5.1.1")
            for r in stairs:
                door = r.get("door") or [(r["x0"] + r["x1"]) / 2, (r["y0"] + r["y1"]) / 2]
                if valves and min(math.dist(door, v["at"][:2]) for v in valves) > 5:
                    self.add("HYDRANT-FAR", "error", "fire", f"no landing_valve within 5 m of the exit door of {r['id']}", (), "NBCS Part F 5.1.1(g)", [*door, f * self.H])
        self.need_total("fire_tank", "litres", fire["tank_l"], "fire", "NBCS Part F Table 7K (see basis notes)", "l")
        duty = [e for e in self.by_type["fire_pump"] if e.get("props", {}).get("lpm", 0) >= fire["pump_lpm"]]
        if len(duty) < 2:
            self.add("CAPACITY", "error", "fire", f"need 2 fire_pump (duty + equal standby) of {fire['pump_lpm']} l/min, found {len(duty)}",
                     [e["id"] for e in self.by_type["fire_pump"]], "NBCS Part F Table 7K note 1")
        if not self.by_type["jockey_pump"]:
            self.add("MISSING", "error", "fire", "no jockey_pump", (), "NBCS Part F Table 7K note 1")

    def sanitary(self):
        n = self.basis["per_floor"]; T = "NBCS Part E Sec 2 Table 1"
        for f in range(self.b["floors"]):
            for kind in ("wc", "basin"):
                for g in ("male", "female"):
                    have = sum(1 for e in self.on_floor(kind, f) if e.get("props", {}).get("gender") == g)
                    if have < n[f"{kind}_{g}"]:
                        self.add("FIXTURES", "error", "plumbing", f"floor {f}: {have} {g} {kind}, need {n[f'{kind}_{g}']}", (), T)
            for kind in ("urinal", "drinking_water", "cleaner_sink"):
                have = self.on_floor(kind, f)
                if len(have) < n[kind]:
                    self.add("FIXTURES", "error", "plumbing", f"floor {f}: {len(have)} {kind}, need {n[kind]}", (), T)
            for e in self.on_floor("drinking_water", f):
                r = self.room_at(e["at"][0], e["at"][1], f)
                if r and r["type"] == "toilet":
                    self.add("FIXTURES", "error", "plumbing", f"{e['id']}: drinking water point inside a toilet", (e["id"],), "NBCS Part E Sec 2 4.2.5.1(c)", e["at"])
        self.need_total("domestic_tank", "litres", self.basis["water_lpd"]["total"], "plumbing",
                        "NBCS Part E Sec 1 Table 1 (45 l/head/day); one day storage is project practice", "l")

    def air(self):
        need = self.basis["per_floor"]["outdoor_air_lps"]
        for f in range(self.b["floors"]):
            have = sum(e.get("props", {}).get("oa_lps", 0) for e in self.on_floor("diffuser", f))
            if have + 1e-6 < need:
                self.add("OUTDOOR-AIR", "error", "hvac", f"floor {f}: {have:g} l/s outdoor air, need {need:g}", (), "NBCS Part D Sec 3 Table 7 (office)")
        for r in self.b["rooms"]:
            inside = lambda kind: any(self.room_at(e["at"][0], e["at"][1], r["floor"]) is r for e in self.on_floor(kind, r["floor"]))
            if r["type"] == "toilet" and not inside("exhaust_grille"):
                self.add("EXHAUST", "error", "hvac", f"{r['id']}: no exhaust_grille", (), "Project practice")
            if r["type"] in ("office", "meeting", "cabin") and not inside("diffuser"):
                self.add("NO-SUPPLY", "error", "hvac", f"{r['id']}: no diffuser", (), "NBCS Part D Sec 3 Table 7")

    def power(self):
        kw = sum(self.basis["electrical_kw"].values())
        extra = sum(e.get("props", {}).get("kw", 0) for e in self.els if not e.get("props", {}).get("standby"))
        self.need_total("main_panel", "kva", round((kw + extra) / 0.9, 1), "electrical",
                        "NBCS Part D Sec 2 (13 W/m2 light, 55 W/m2 power at 50 %) + listed loads; pf 0.9 assumed", "kVA")
        for f in range(self.b["floors"]):
            if not self.on_floor("floor_panel", f):
                self.add("MISSING", "error", "electrical", f"no floor_panel on floor {f}", (), "Project practice")
            for e in self.on_floor("floor_panel", f):
                r = self.room_at(e["at"][0], e["at"][1], f)
                if r and r["type"] == "toilet":
                    self.add("PANEL-PLACE", "error", "electrical", f"{e['id']} is in a toilet", (e["id"],), "Project practice", e["at"])

    def cooling(self):
        units = self.by_type["cooling_unit"]
        loads = [e["props"]["cooling_load_kw"] for e in units if "cooling_load_kw" in e.get("props", {})]
        if not units or not loads:
            self.add("COOLING", "error", "cooling", "cooling_unit needs props.capacity_kw and props.cooling_load_kw (from a load calculation)", (), "NBCS Part D Sec 3")
        else:
            self.need_total("cooling_unit", "capacity_kw", max(loads), "cooling", "Declared cooling load", "kW")

    def egress(self):
        lim = self.basis["max_travel_m"]
        for r in self.b["rooms"]:
            if r["type"] in NO_OCCUPANTS:
                continue
            doors = [s.get("door") or [(s["x0"] + s["x1"]) / 2, (s["y0"] + s["y1"]) / 2]
                     for s in self.b["rooms"] if s["floor"] == r["floor"] and s["type"] == "stair"]
            far = max(min((abs(x - d[0]) + abs(y - d[1]) for d in doors), default=1e9) for x in (r["x0"], r["x1"]) for y in (r["y0"], r["y1"]))
            if far > lim:
                self.add("TRAVEL", "warning", "architect", f"{r['id']}: about {far:.0f} m to the nearest stair door, limit {lim} m", (), "NBCS Part F Table 4 (screening)")


# ---------------------------------------------------------------- design files
def load_design(proj):
    els, bad, ids = [], [], {}
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    pt = lambda p: isinstance(p, list) and len(p) == 3 and all(map(num, p))
    for d in DISCIPLINES:
        path = Path(proj) / "design" / f"{d}.json"
        if not path.exists():
            bad.append((d, f"design/{d}.json is missing", None)); continue
        data = load(path)
        for i, e in enumerate(data.get("elements", []) if isinstance(data, dict) else []):
            eid = e.get("id") or f"{d}[{i}]"
            err = None
            s = e.get("shape")
            if not e.get("id"): err = "no id"
            elif eid in ids: err = f"duplicate id (also in {ids[eid]})"
            elif not e.get("system") or not e.get("type"): err = "needs 'system' and 'type'"
            elif s in ("pipe", "duct", "tray"):
                P = e.get("points")
                if not (isinstance(P, list) and len(P) >= 2 and all(map(pt, P))): err = "needs 'points': two or more [x,y,z]"
                elif any(math.dist(a, b) < 1e-6 for a, b in zip(P, P[1:])): err = "repeated point"
                elif s == "pipe" and not (num(e.get("dia_mm")) and e["dia_mm"] > 0): err = "needs dia_mm"
                elif s != "pipe" and not all(num(e.get(k)) and e[k] > 0 for k in ("w_mm", "h_mm")): err = "needs w_mm and h_mm"
                elif s != "pipe" and any(sum(abs(p - q) > 1e-6 for p, q in zip(a, b)) != 1 for a, b in zip(P, P[1:])):
                    err = "duct/tray segments must follow one axis"
            elif s in ("point", "box"):
                if not pt(e.get("at")): err = "needs 'at': [x,y,z]"
                elif s == "box" and not (pt(e.get("size")) and min(e["size"]) > 0): err = "needs 'size': [dx,dy,dz]"
            else: err = f"unknown shape {s!r}"
            if err:
                bad.append((d, f"{eid}: {err}", eid)); continue
            ids[eid] = d
            e["discipline"] = d
            els.append(e)
    shape = {e["id"]: e["shape"] for e in els}
    for e in els:
        for c in e.get("connects", []):
            if c not in shape:
                bad.append((e["discipline"], f"{e['id']}: connects to unknown id {c}", e["id"]))
            elif "box" not in (e["shape"], shape[c]):
                bad.append((e["discipline"], f"{e['id']}: 'connects' is only for equipment (box). It must not hide a clash", e["id"]))
    return els, bad


def run_check(proj):
    b = load_building(proj); basis = make_basis(b)
    els, bad = load_design(proj)
    c = Check(b, basis, els)
    for d, msg, eid in bad:
        c.add("SCHEMA", "error", d, msg, [eid] if eid else (), "references/schema.md")
    c.run()
    return b, basis, els, c.issues


def write_report(proj, basis, els, issues):
    d = Path(proj) / "reports"; d.mkdir(exist_ok=True)
    n = 1 + max([int(m.group(1)) for p in d.glob("round-*.json") if (m := re.match(r"round-(\d+)$", p.stem))], default=0)
    err = [i for i in issues if i["severity"] == "error"]
    (d / f"round-{n}.json").write_text(json.dumps({"round": n, "errors": len(err), "warnings": len(issues) - len(err),
                                                   "elements": len(els), "issues": issues}, indent=1), encoding="utf-8")
    md = [f"# Check round {n}: {basis['project']}", "", f"{len(els)} elements, **{len(err)} errors**, {len(issues) - len(err)} warnings", ""]
    for owner in sorted({i["fix_owner"] for i in issues}):
        md += [f"## {owner}", "", "| Rule | Sev | Issue | At | Clause |", "|---|---|---|---|---|"]
        md += [f"| {i['rule']} | {i['severity']} | {i['message']} | {i['at'] or ''} | {i['clause']} |".replace("\n", " ")
               for i in issues if i["fix_owner"] == owner] + [""]
    md += ["## Basis notes", ""] + [f"- {x}" for x in basis["notes"]]
    md += ["", "Not checked: hydraulics, duct and cable sizing, detector spacing (IS 2189), extinguisher count (IS 2190), "
           "earthing (IS 3043), sprinkler obstruction, wall sleeves and fire-stopping. Needs review by licensed engineers."]
    (d / f"round-{n}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return n, len(err)


def main(argv):
    if len(argv) != 3 or argv[1] not in ("basis", "check", "view"):
        sys.exit(__doc__)
    cmd, proj = argv[1], Path(argv[2])
    if cmd == "basis":
        basis = make_basis(load_building(proj))
        text = json.dumps(basis, indent=2)
        (proj / "basis.json").write_text(text + "\n", encoding="utf-8"); print(text)
        return 0
    b, basis, els, issues = run_check(proj)
    if cmd == "check":
        n, errors = write_report(proj, basis, els, issues)
        print(f"round {n}: {len(els)} elements, {errors} errors, {len(issues) - errors} warnings -> {proj}/reports/round-{n}.md")
        for (o, r), k in sorted(Counter((i["fix_owner"], i["rule"]) for i in issues).items()):
            print(f"  {o:<11}{r:<15}{k}")
        return 1 if errors else 0
    tpl = (Path(__file__).parent.parent / "assets" / "viewer.html").read_text(encoding="utf-8")
    data = json.dumps({"building": b, "basis": basis, "elements": els, "issues": issues}, separators=(",", ":")).replace("<", "\\u003c")
    (proj / "view.html").write_text(tpl.replace("/*DATA*/null", data), encoding="utf-8")
    print(proj / "view.html")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
