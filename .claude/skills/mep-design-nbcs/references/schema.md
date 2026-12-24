# File format

Units: metres for positions, millimetres for sizes. `z = 0` is the ground floor level; floor `f` starts at `f * floor_height`.

## building.json

| Key | Meaning |
|---|---|
| `name`, `bye_law` | Text. `bye_law` is `"NOT CONFIRMED"` until the user confirms it |
| `occupancy` | `"E-I"` only |
| `floors`, `floor_height`, `slab` | Count, floor-to-floor, slab thickness |
| `height` | Optional. Building height if it is not floors x floor_height |
| `footprint` | `[x0, y0, x1, y1]` |
| `rooms` | Rectangles that together cover every floor, with no overlap |
| `columns` | `{x, y, w, d}`, same on every floor |
| `beams` | `{x0, y0, x1, y1, depth}`; depth is measured below the slab |
| `clearance_mm` | Gap between systems, default 25 (project choice) |
| `ev_parking`, `sprinklered_basement` | `true` raises the protection level |
| `fire_duration_min` | Optional, inside the range for the level (Table 7K) |
| `min_headroom` | Where there is no ceiling, default 2.4 |

Room: `{id, floor, type, x0, y0, x1, y1}` plus optional
- `ceiling`: false-ceiling height above the floor. Leave out if there is none.
- `door`: `[x, y]` of a stair door.
- `fire_separated`: true only if walls are 30 min rated with doors. Needed for light hazard.
- `hazard`: `light`, `ordinary` or `high`, to override.
- `sprinkler_exempt`: the reason, as text.

Types: `office`, `cabin`, `meeting`, `lobby`, `corridor`, `pantry`, `toilet`, `store`, `server`, `elec_room`, `stair`, `lift`,
`shaft_wet`, `shaft_hvac`, `shaft_elec`.

## design/DISCIPLINE.json

`{"discipline": "fire", "elements": [ ... ]}`. Every element has `id` (unique in the project), `system`, `type`, `shape`.

| `shape` | Needs |
|---|---|
| `pipe` | `points` `[[x,y,z], ...]`, `dia_mm`. Any direction |
| `duct`, `tray` | `points`, `w_mm`, `h_mm`. Each segment along one axis |
| `box` | `at` (centre), `size` `[dx,dy,dz]` |
| `point` | `at` |

Optional:
- `role: "source"`: where the system starts (AHU, tank, panel; for drains the discharge point). Each system needs one, and every
  element must touch a path back to it. Branches must start on the main's centreline.
- `insulation_mm`: added to the clash size.
- `drop: true`: a local vertical drop inside one floor. Longer runs go in a shaft.
- `connects: [ids]`: a real joint between equipment (`box`) and another system.
- `standalone: true`: no pipework expected (extinguisher, detector).
- `vent: true`, `props: {...}`, `note`.

Soil and waste pipes list their points in flow direction.

Systems: `supply_air return_air exhaust smoke` · `chw refrigerant condensate` · `cold_water hot_water flushing soil waste rainwater` ·
`sprinkler hydrant portable` · `power data fire_alarm`

Types the checker looks for:

| Discipline | Types and `props` |
|---|---|
| hvac | `diffuser {oa_lps}`, `exhaust_grille` |
| cooling | `cooling_unit {capacity_kw, cooling_load_kw}` |
| plumbing | `wc`, `basin` `{gender: male/female}`, `urinal`, `drinking_water`, `cleaner_sink`, `domestic_tank {litres}` |
| fire | `sprinkler` (`void: true` on the element if inside the ceiling void), `down_comer` or `wet_riser`, `landing_valve`, `hose_reel`, `yard_hydrant`, `extinguisher`, `fire_tank {litres}`, `fire_pump {lpm}` x2, `jockey_pump` |
| electrical | `main_panel {kva}`, `floor_panel`, `detector`, `pa_speaker` |

Any element with `props.kw` is added to the electrical demand unless `props.standby` is true.
