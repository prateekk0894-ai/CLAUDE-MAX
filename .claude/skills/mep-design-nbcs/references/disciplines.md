# Discipline briefs

"Code" lines are in `codes.md` with clauses. "Practice" lines are common engineering practice, not code: change them if the
project engineer says so.

## All designers

- Write a short generator script with loops, not hand-typed coordinates. See `examples/office-2f/generate.py`.
- Vertical runs go in the right shaft: wet, HVAC or electrical. Nothing passes through stairs or lift wells.
- No wet pipe through an electrical room, server room or electrical shaft.
- Mark any size you did not calculate with `"note": "assumed"`. Never invent a calculation result.

### Starting zones in the ceiling void (practice)

For a void of about 750 mm: 3.6 m floor, 2.7 m ceiling, 150 mm slab, 350 mm beams. Heights are above the floor. Recalculate for
each building.

| Height | Use |
|---|---|
| 2.72 - 2.77 | Cable trays, crossing under ducts |
| 2.75 - 2.95 | Ducts |
| about 2.90 | Cold water, only near the toilet core |
| about 3.02 | Sprinkler pipes, over ducts and under beams |
| 2.85 - 3.15 | Soil drains of the floor above, only near the wet shaft |

If beams are deeper than 400 mm, turn mains to run between beams or ask about a lower ceiling.

## hvac

Air side: AHU or fresh-air unit, supply, return, toilet exhaust, smoke exhaust if there is an atrium.
- Code: outdoor air per person and per m2 (`basis.json`, `per_floor.outdoor_air_lps`). Ducts not through exits.
- Practice: at least one diffuser in each occupied room and an exhaust grille in each toilet. Keep duct air speed near 5-7 m/s in
  mains and 3-4 m/s in branches, and state the speed used.
- Atrium: Annex E asks for 6 air changes per hour over the top 15 m in business use, with fans rated 250 °C for 120 min.

## cooling

Water or refrigerant side: chiller, VRF or split units, chilled water, condensate.
- Calculate the cooling load (envelope, people, light, equipment, outdoor air) for the city's design weather. Put it in
  `cooling_load_kw`. If you only have a rule of thumb, say so in `note`.
- Insulate chilled water and refrigerant pipes and set `insulation_mm`.
- Condensate falls by gravity to a drain.

## plumbing

Cold water, flushing, soil, waste, rainwater.
- Code: 45 l per head per day for offices; fixture counts in `per_floor`; drain slopes from Table 24. No drinking point in toilets.
- Practice: soil pipe at least 100 mm; one day of domestic storage; waste pipes under 100 mm at 1 in 50.
- Fixtures on floor `f` drain below that floor's slab, in the void of the floor under it. Tell `fire` where drains cross.
- Dual plumbing (treated water for flushing) is encouraged by NBCS Part E.

## fire

Sprinklers, risers, hose reels, landing valves, tank, pumps, extinguishers.
- Code: hazard class per room is in `basis.json`. Most open offices are **ordinary** hazard, 12 m2 per head, because light hazard
  only covers fire-separated compartments up to 126 m2.
- Heads: at most 4.5 m apart, at least 1.8 m apart, at least 0.1 m from walls, at most half the spacing from walls, deflector
  75-450 mm below the ceiling.
- Voids deeper than 800 mm need a second layer of heads with `void: true`.
- Place the tank and pump room for real: flooded suction, no other equipment inside, reachable from ground level.
- Pipe sizes need a hydraulic calculation. Mark sizes `assumed` until then.

## electrical

Power, trays, panels, detection, public address.
- Code: load densities in `basis.json`. Add lifts, pumps and HVAC as `props.kw` on their elements.
- Detector in every room except shafts. Spacing must follow IS 2189:2026, which this skill does not contain: say it is unchecked.
- Wiring in the false ceiling runs in metal conduit (Part F). Keep low-voltage and data wiring separate from power.
- Earthing to IS 3043, wiring to IS 732: list as open items if not designed.

## Reviewer

The script already checks clashes, connection, slopes, sprinkler geometry, counts and capacities. Look for the rest:
1. Is the building model honest? Check `sprinkler_exempt`, `fire_separated`, `connects`, `standalone` and `drop` uses.
2. Are results shown without a calculation? Loads, pipe, duct and cable sizes.
3. Obstructions: ducts wider than about 1.2 m under a sprinkler, beams beside heads (IS 15105 Table 9).
4. Access: valves, panels, filters and dampers can be reached and removed.
5. Fire-stopping and dampers where services cross fire walls and floors.
6. Tank and pump room: real size, real place, weight on the roof. 1,000 litres weighs 1 tonne.
7. Two exits, stair type, travel distance: raise with the architect.
8. Emergency power for fire pumps, smoke fans, alarm and exit lighting.
9. Does each note in `basis.json` have an answer or an open item?
