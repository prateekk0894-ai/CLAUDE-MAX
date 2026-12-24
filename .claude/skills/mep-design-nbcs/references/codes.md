# Code values used, and where they come from

Checked on 24 December 2026.

- **SP 7:2026, National Building Construction Standards 2026 (NBCS 2026)** is the current edition. It supersedes SP 7:2016 (NBC 2016).
  The BIS portal shows revision 04 with no amendment. Free PDF: https://standards.bis.gov.in, search "SP 7", open SP 7:2026,
  One-Click Download (2,999 pages). Values below marked NBCS were read from that PDF.
- **IS 15105:2021**, sprinklers. Values were read from a scan of the standard.
- The PDFs are not stored in this repo. Download them from BIS.

## Legal status

NBCS 2026 says it is voluntary and non-binding. Fire services are a State subject. What binds a project is the State or local bye-law
and the Fire NOC, which may still cite NBC 2016. Differences that matter most:

| | NBC 2016 | NBCS 2026 |
|---|---|---|
| High-rise | 15 m and above | 24 m and above |
| Fire water | Litres in Table 7 | Protection level, then Tables 7K / 7M |
| Part numbers | Fire is Part 4 | Fire is Part F |

If the authority uses NBC 2016, this tool's fire basis does **not** apply. Get the tank, pump and riser values from NBC 2016 Table 7 and
the bye-law, and have the fire consultant confirm them.

## Values in scripts/mep.py

| Topic | Value | Source |
|---|---|---|
| Where Part F applies, business | Above 15 m height or 750 m2 floor area | NBCS Part F 1.2 |
| Business systems, up to 45 m | 500-1,000 m2 CL-2 with down-comer; 1,001-3,000 m2 CL-3; from 3,001 m2 CL-4 with wet riser and yard hydrant. All: extinguisher, hose reel, sprinkler, detection, voice evacuation | NBCS Part F Table 7E |
| 45-60 m | CL-5 | Table 7E |
| Above 60 m | Multi-level pumping by calculation: tool stops | Table 7E note 4 |
| Sprinklered basement / EV parking | At least CL-3 / CL-5 | Table 7E notes 1, 2 |
| Flow, pump, duration | CL-1 to CL-6 rows | NBCS Part F Table 7K |
| Mains, business | 100 mm up to 15 m, 150 mm above | NBCS Part F Table 8 |
| Hydrant pressure | 3.5 to 7.0 bar (shown, not calculated) | NBCS Part F 5.1.1(f) |
| Landing valve | Within 5 m of the fire exit door | NBCS Part F 5.1.1(g) |
| Void sprinklers | Ceiling void deeper than 800 mm | NBCS Part F 5.1.3(c) |
| Water kept out of electrical rooms | | NBCS Part F 5.1.3(m) |
| Travel distance, business | 60 m sprinklered, 30 m not | NBCS Part F Table 4 |
| Fire compartment, business | 3,000 m2 sprinklered, 750 m2 not | NBCS Part F Table 6 |
| Egress occupants, business | 7.1 m2 net per person | NBCS Part F Table 2 |
| Ducts not through exits | | NBCS Part F 3.5.7.3.1 |
| Atrium | 6 air changes per hour over the top 15 m (business) | NBCS Part F Annex E |
| Light hazard | Fire-separated compartments up to 126 m2, else ordinary | IS 15105 5.2.2, 5.3.2 |
| Density and area | Light 2.25 over 84 m2; ordinary 5 over 360 m2; high 12.2 l/min/m2 over 260 m2 | IS 15105 8.1 |
| Area per pendent/upright head | 21 / 12 / 9 m2 | IS 15105 9.17.1 |
| Spacing | Max 4.5 / 4.5 / 3.75 m; min 1.8 m; wall half spacing, min 100 mm | IS 15105 9.17.2-9.17.5 |
| Deflector | 75-450 mm below a non-combustible ceiling | IS 15105 Table 8 |
| Population, offices | 1 per 10 m2 | NBCS Part E Sec 1, 4.1 |
| Water, offices | 25 domestic + 20 flushing = 45 l/head/day | NBCS Part E Sec 1 Table 1 |
| Office fixtures | WC 1 per 25 men, 1 per 15 women; urinals by table; basin 1 per 25; drinking 1 per 100; cleaner's sink 1 per floor; half men, half women | NBCS Part E Sec 2 Table 1 |
| Drain slope | 100 mm 1 in 57; 150 mm 1 in 100; 200 mm 1 in 145 ... | NBCS Part E Sec 2 Table 24 |
| Outdoor air, office | 2.5 l/s per person + 0.3 l/s per m2 | NBCS Part D Sec 3 Table 7 |
| Electrical load, if nothing better | Lighting 13 W/m2, power 55 W/m2, diversity up to 50 %; lifts, pumps and ventilation extra | NBCS Part D Sec 2 |

## Our own readings: confirm with the engineer

- Table 7E says "area" without saying floor or total. The tool uses **total built-up area**, the stricter reading.
- NBCS gives no tank litres for a single business building. The tool takes the largest of Table 7K demand + 20 %, the rated pump
  flow, and the IS 15105 density x area, times the duration (longest in the range unless set).
- Pump size is raised if 140 % of the Table 7K pump cannot deliver the IS 15105 sprinkler flow.
- Outdoor air is the breathing-zone rate. The table's notes and air-distribution effectiveness are not applied.
- Not code: 25 mm clearance, one-day domestic storage, power factor 0.9, 1 in 50 for waste pipes under 100 mm.

## Related standards (editions listed in NBCS 2026)

IS 2189:2026 fire detection · IS 2190:2024 extinguishers · IS 884:2025 hose reels · IS 3844:1989 internal hydrants · IS 13039:2014
external hydrants · IS 15325:2020 water spray · IS 15519:2020 water mist · IS 732:2019 wiring · IS 3043:2018 earthing (BIS search
results mention a 2026 revision: check) · SP 30:2023 National Electrical Code · IS 3646 (Part 1):2025 lighting · IS 2065:1983 water
supply · IS 1742:1983 drainage · IS 655:2006 ducts.

Their content is **not** in this skill. Do not state their requirements from memory.

## Other occupancies

NBCS 2026 Part F has one table each: 7A residential, 7B educational, 7C institutional, 7D assembly, 7F mercantile, 7G industrial,
7H storage, 7J hazardous. Data centres (E-II) are in 7E with Annex F. To add one:
1. Read its Part F table with all notes, and its rows in Tables 2, 4, 6 and 8 and clause 1.2.
2. Read its rows in Part E Sec 1 Table 1 (water), Part E Sec 2 (fixtures) and Part D Sec 3 Table 7 (air).
3. Add the values to `make_basis`, with boundary tests, and list them here.
