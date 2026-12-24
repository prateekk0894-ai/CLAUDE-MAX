#!/usr/bin/env python3
"""Worked example: 2-floor, 24 x 15 m office. Writes building.json and design/*.json.
Shows how a designer agent should work: a short generator script, not hand-typed coordinates."""
import json
from pathlib import Path

OUT = Path(__file__).parent
H, SLAB, CEIL, N = 3.6, 0.15, 2.7, 2
ROOF = N * H

ROOMS = [("stair", "stair", 0, 0, 3.5, 6, {"door": [3.5, 3], "sprinkler_exempt": "exit stair"}),
         ("shaft-wet", "shaft_wet", 0, 6, 3.5, 7.2, {}),
         ("toilet-m", "toilet", 0, 7.2, 3.5, 11, {"ceiling": CEIL}),
         ("toilet-f", "toilet", 0, 11, 3.5, 15, {"ceiling": CEIL}),
         ("lobby", "lobby", 3.5, 0, 8, 3.5, {"ceiling": CEIL}),
         ("corridor", "corridor", 3.5, 3.5, 5.5, 15, {"ceiling": CEIL}),
         ("shaft-hvac", "shaft_hvac", 5.5, 3.5, 8, 6, {}),
         ("elec", "elec_room", 5.5, 6, 8, 9.5, {"sprinkler_exempt": "electrical room: clean agent"}),
         ("shaft-elec", "shaft_elec", 5.5, 9.5, 8, 11, {}),
         ("pantry", "pantry", 5.5, 11, 8, 15, {"ceiling": CEIL}),
         ("office", "office", 8, 0, 24, 10.5, {"ceiling": CEIL}),
         ("meeting", "meeting", 8, 10.5, 14, 15, {"ceiling": CEIL}),
         ("cabin-1", "cabin", 14, 10.5, 19, 15, {"ceiling": CEIL}),
         ("cabin-2", "cabin", 19, 10.5, 24, 15, {"ceiling": CEIL})]
building = {
    "name": "Example office, 2 floors", "occupancy": "E-I", "bye_law": "NOT CONFIRMED", "floors": N,
    "floor_height": H, "slab": SLAB, "footprint": [0, 0, 24, 15], "clearance_mm": 25,
    "rooms": [dict(id=f"{n}-{f}", type=t, floor=f, x0=a, y0=b, x1=c, y1=d, **k) for f in range(N) for n, t, a, b, c, d, k in ROOMS],
    "columns": [{"x": x, "y": y, "w": 0.4, "d": 0.4} for x in (0.2, 8, 16, 23.8) for y in (0.2, 7.5, 14.8)],
    "beams": [{"x0": x - .15, "x1": x + .15, "y0": 0, "y1": 15, "depth": 0.35} for x in (8, 16)] +
             [{"x0": 0, "x1": 24, "y0": 7.35, "y1": 7.65, "depth": 0.35}]}

D = {k: [] for k in ("hvac", "cooling", "plumbing", "fire", "electrical")}


def add(d, id, system, type, shape, **k):
    D[d].append(dict(id=id, system=system, type=type, shape=shape, **k))


def pipe(d, id, system, type, dia, *pts, **k):
    add(d, id, system, type, "pipe", dia_mm=dia, points=[list(p) for p in pts], **k)


def duct(id, system, w, h, *pts, **k):
    add("hvac", id, system, "duct", "duct", w_mm=w, h_mm=h, points=[list(p) for p in pts], **k)


# ---- roof plant
add("hvac", "ahu", "supply_air", "ahu", "box", at=[6.75, 4.4, ROOF + 1], size=[2.2, 1.6, 1], role="source", props={"kw": 5.5},
    connects=["ra-riser", "chw-s", "chw-r"])
duct("sa-riser", "supply_air", 500, 400, (6.1, 4.2, ROOF + .6), (6.1, 4.2, 2.85))
duct("ra-riser", "return_air", 500, 400, (7.3, 5.4, ROOF + .3), (7.3, 5.4, 2.85), role="source")
add("hvac", "ex-fan", "exhaust", "fan", "box", at=[3.2, 6.4, ROOF + .5], size=[.4, .4, .4], role="source", props={"kw": .4})
duct("ex-riser", "exhaust", 200, 200, (3.2, 6.4, ROOF + .4), (3.2, 6.4, 2.875))
add("cooling", "chiller", "chw", "cooling_unit", "box", at=[12, 5, ROOF + 1], size=[2.5, 1.2, 1.5], role="source",
    props={"capacity_kw": 90, "cooling_load_kw": 80, "kw": 28, "note": "load is a placeholder, not a calculation"})
pipe("cooling", "chw-s", "chw", "pipe", 65, (10.8, 4.8, ROOF + 1), (7.8, 4.8, ROOF + 1), insulation_mm=25)
pipe("cooling", "chw-r", "chw", "pipe", 65, (10.8, 5.1, ROOF + .8), (7.8, 5.1, ROOF + .8), insulation_mm=25)
add("plumbing", "oht", "cold_water", "domestic_tank", "box", at=[1.9, 5, ROOF + 1.2], size=[1.6, 1.6, 1.6], role="source", props={"litres": 3500})
add("fire", "fire-tank", "hydrant", "fire_tank", "box", at=[2, 1.5, ROOF + 1.5], size=[3.8, 2.8, 2.6], role="source", props={"litres": 108000},
    note="Drawn small: 108 m3 needs a ground or underground tank; siting is an open item")
for i, (t, lpm, kw) in enumerate((("fire_pump", 1286, 22), ("fire_pump", 1286, 22), ("jockey_pump", 180, 3))):
    add("fire", f"{t}-{i}", "hydrant", t, "box", at=[4.4 + i, 1.5, ROOF + .5], size=[.8, .6, .6], standalone=True,
        props={"lpm": lpm, "kw": kw, "standby": i == 1})

# ---- risers
pipe("fire", "downcomer", "hydrant", "down_comer", 100, (.4, 2.8, ROOF + .4), (.4, 7.0, ROOF + .4), (.4, 7.0, 1.0))
pipe("fire", "spr-riser", "sprinkler", "riser", 80, (2.2, 7.0, ROOF + .2), (2.2, 7.0, 3.02), role="source",
     note="fed from the pump set through the ICV; pump room pipework is not modelled")
pipe("plumbing", "cw-riser", "cold_water", "riser", 40, (1.6, 5.6, ROOF + .6), (1.6, 6.4, ROOF + .6), (1.6, 6.4, 2.9))
pipe("plumbing", "soil-stack", "soil", "stack", 100, (1.2, 6.75, ROOF + .6), (1.2, 6.75, -.8))
pipe("plumbing", "house-drain", "soil", "drain", 150, (1.2, 6.75, -.8), (-3, 6.75, -.85), role="source")
add("electrical", "main-panel", "power", "main_panel", "box", at=[7.4, 8.2, 1], size=[.8, 1.6, 2], role="source", props={"kva": 100})
add("electrical", "elec-riser", "power", "tray", "tray", w_mm=300, h_mm=50, points=[[6.7, 10.2, 1], [6.7, 10.2, H + 2.745]])
add("electrical", "main-feed", "power", "tray", "tray", w_mm=200, h_mm=50, drop=True, points=[[7.4, 8.9, 1.5], [7.4, 8.9, 2.65], [7.4, 10.2, 2.65], [6.7, 10.2, 2.65]])

for f in range(N):
    z = f * H
    P = lambda x, y, h: (x, y, round(z + h, 4))
    # ---- hvac: ducts 2.75-2.95
    duct(f"sa-main-{f}", "supply_air", 500, 200, P(6.1, 4.4, 2.85), P(20.3, 4.4, 2.85))
    duct(f"ra-{f}", "return_air", 500, 200, P(7.3, 5.4, 2.85), P(9.2, 5.4, 2.85))
    n = 0
    for x in (11, 16.8, 20):
        duct(f"sa-br-{f}-{x}", "supply_air", 250, 150, P(x, 2, 2.875), P(x, 12.6, 2.875))
        for y in (2, 7, 12.6):
            duct(f"sa-dr-{f}-{n}", "supply_air", 200, 200, P(x, y, 2.85), P(x, y, 2.7), drop=True)
            add("hvac", f"diff-{f}-{n}", "supply_air", "diffuser", "box", at=P(x, y, 2.69), size=[.45, .45, .02], props={"oa_lps": 25})
            n += 1
    duct(f"ex-{f}", "exhaust", 200, 150, P(3.2, 6.4, 2.875), P(3.2, 13, 2.875))
    for y in (9.2, 13):
        duct(f"ex-dr-{f}-{y}", "exhaust", 150, 150, P(3.2, y, 2.85), P(3.2, y, 2.7), drop=True)
        add("hvac", f"eg-{f}-{y}", "exhaust", "exhaust_grille", "box", at=P(3.2, y, 2.69), size=[.3, .3, .02])
    # ---- fire: sprinkler pipes at 3.02, heads 80 mm below ceiling
    s = lambda id, dia, *p: pipe("fire", f"{id}-{f}", "sprinkler", "pipe", dia, *p)
    s("spr-main", 50, P(2.2, 7, 3.02), P(4.5, 7, 3.02))
    s("spr-corr", 50, P(4.5, 1.75, 3.02), P(4.5, 14, 3.02))
    s("spr-cross", 50, P(4.5, 2.6, 3.02), P(22, 2.6, 3.02))
    s("spr-north", 40, P(22, 9.1875, 3.02), P(22, 12.75, 3.02), P(9.5, 12.75, 3.02))
    heads = []
    for x in (10, 14, 18, 22):
        s(f"spr-rng-{x}", 32, P(x, 1.3125, 3.02), P(x, 9.1875, 3.02))
        heads += [(x, y) for y in (1.3125, 3.9375, 6.5625, 9.1875)]
    for x in (9.5, 12.5, 15.25, 17.75, 20.25, 22.75):
        s(f"spr-arm-{x}", 25, P(x, 11.625, 3.02), P(x, 13.875, 3.02))
        heads += [(x, 11.625), (x, 13.875)]
    s("spr-north-e", 32, P(22, 12.75, 3.02), P(22.75, 12.75, 3.02))
    s("spr-lobby", 25, P(4.5, 1.75, 3.02), P(6.8, 1.75, 3.02))
    heads += [(4.7, 1.75), (6.8, 1.75)] + [(4.5, y) for y in (5.4167, 9.25, 13.0833)]
    for y in (8.15, 10.05, 12, 14):
        s(f"spr-wc-{y}", 25, P(4.5, y, 3.02), P(1.75, y, 3.02))
        heads.append((1.75, y))
    for y in (12, 14):
        s(f"spr-pan-{y}", 25, P(4.5, y, 3.02), P(6.75, y, 3.02))
        heads.append((6.75, y))
    for i, (x, y) in enumerate(heads):
        pipe("fire", f"spr-dr-{f}-{i}", "sprinkler", "drop", 25, P(x, y, 3.02), P(x, y, 2.66), drop=True)
        add("fire", f"spr-{f}-{i}", "sprinkler", "sprinkler", "point", at=P(x, y, 2.62))
    add("fire", f"valve-{f}", "hydrant", "landing_valve", "box", at=P(.4, 6.85, 1.1), size=[.2, .2, .2])
    add("fire", f"reel-{f}", "hydrant", "hose_reel", "box", at=P(.4, 6.8, 1.6), size=[.5, .3, .5])
    for x, y in ((5, .3), (23.5, 6)):
        add("fire", f"ext-{f}-{x}", "portable", "extinguisher", "point", at=P(x, y, 1.0), standalone=True)
    # ---- plumbing: floor f fixtures drain below the slab of floor f
    top = -.47 if f else -.55
    fix = lambda id, kind, x, y, h=.4, **p: add("plumbing", f"{id}-{f}", "soil", kind, "point", at=P(x, y, h), props=p)
    run = lambda y: top - (14.5 - y) / 50
    pipe("plumbing", f"soil-pan-{f}", "soil", "drain", 100, P(6.2, 14.5, top + .11), P(1.2, 14.5, top))
    pipe("plumbing", f"soil-run-{f}", "soil", "drain", 100, P(1.2, 14.5, top), P(1.2, 6.75, run(6.75)))
    for id, kind, x, y, g in (("wc-f1", "wc", 1.2, 14.2, "female"), ("wc-f2", "wc", 1.2, 13.2, "female"), ("bas-f", "basin", 1.2, 11.6, "female"),
                              ("wc-m", "wc", 1.2, 10.5, "male"), ("ur-1", "urinal", 1.2, 9.6, "male"), ("ur-2", "urinal", 1.2, 8.8, "male"),
                              ("bas-m", "basin", 1.2, 8.35, "male"), ("sink", "cleaner_sink", 1.2, 7.9, None)):
        fix(id, kind, x, y, gender=g)
        pipe("plumbing", f"dr-{id}-{f}", "soil", "drop", 100, P(x, y, .4), P(x, y, run(y)), drop=True)
    fix("water", "drinking_water", 6.2, 14.5, 1.0)
    pipe("plumbing", f"dr-water-{f}", "soil", "drop", 100, P(6.2, 14.5, 1.0), P(6.2, 14.5, top + .11), drop=True)
    pipe("plumbing", f"cw-{f}", "cold_water", "pipe", 25, P(1.6, 6.4, 2.9), P(.6, 6.4, 2.9), P(.6, 14.2, 2.9), P(6.5, 14.2, 2.9))
    pipe("plumbing", f"cw-dr-p-{f}", "cold_water", "drop", 20, P(6.5, 14.2, 2.9), P(6.5, 14.2, 1.1), drop=True)
    for y in (8.35, 9.6, 10.5, 11.6, 13.2):
        pipe("plumbing", f"cw-dr-{y}-{f}", "cold_water", "drop", 20, P(.6, y, 2.9), P(.6, y, .6), drop=True)
    # ---- electrical: trays at 2.72-2.77, below ducts
    tray = lambda id, *p: add("electrical", f"{id}-{f}", "power", "tray", "tray", w_mm=200, h_mm=50, points=[list(q) for q in p])
    tray("tray-e", P(6.7, 10.2, 2.745), P(22.5, 10.2, 2.745))
    tray("tray-w", P(6.7, 10.2, 2.745), P(4, 10.2, 2.745), P(4, 2, 2.745))
    add("electrical", f"db-{f}", "power", "floor_panel", "box", at=P(6.4, 9.3, 1.3), size=[.6, .2, .8])
    tray("db-feed", P(6.4, 9.3, 1.5), P(6.4, 9.3, 2.65), P(6.4, 10.2, 2.65), P(6.7, 10.2, 2.65))
    D["electrical"][-1]["drop"] = True
    for n_, t, a, b, c, d, k in ROOMS:
        if "shaft" not in t:
            hh = k.get("ceiling", H - SLAB)
            add("electrical", f"det-{n_}-{f}", "fire_alarm", "detector", "point", at=P((a + c) / 2 + .35, (b + d) / 2 + .3, hh - .05), standalone=True)
    add("electrical", f"spk-{f}", "fire_alarm", "pa_speaker", "point", at=P(4.9, 7.6, 2.65), standalone=True)

if __name__ == "__main__":
    (OUT / "design").mkdir(exist_ok=True)
    (OUT / "building.json").write_text(json.dumps(building, indent=1) + "\n")
    for k, v in D.items():
        rows = ",\n".join(json.dumps(e) for e in v)
        (OUT / "design" / f"{k}.json").write_text(f'{{"discipline": "{k}", "elements": [\n{rows}\n]}}\n')
    print({k: len(v) for k, v in D.items()})
