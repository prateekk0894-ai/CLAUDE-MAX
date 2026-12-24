---
name: mep-design-nbcs
description: Design coordinated MEP services (HVAC, cooling, plumbing and drainage, fire fighting, electrical) for an Indian office building with a team of agents, five designers plus one reviewer, checked against NBCS 2026 (SP 7:2026, the successor to NBC 2016) and IS codes, with clash detection and a 3D viewer. Use when the user asks for MEP or building-services design, a sprinkler, duct, plumbing or cable-tray layout, clash detection, or an NBC / NBCS / IS code check for a building in India, including in Hindi or Hinglish.
---

# MEP design to NBCS 2026 and IS codes

Five designer agents each draw one discipline. A script finds clashes and code failures. A sixth agent reviews
what the script cannot. Designers fix, and the loop repeats until clean.

Result: a **preliminary** design. It is not for construction and not a Fire NOC submission. Say so when you deliver.

`SKILL` below is this file's folder. Tools need only Python 3.8+.

## 1. Get the brief

Ask only for what is missing, in one go:
- State and city, and which code the local bye-law or fire authority applies. NBCS 2026 is voluntary until adopted, and many
  authorities may still use NBC 2016. If unknown, write `"bye_law": "NOT CONFIRMED"` and carry on.
- Floors, floor-to-floor height, floor size, room layout, stairs, shafts, beams and columns.
- Basement, EV parking, kitchen, atrium, server room.

If there is no plan yet, propose a simple one, say it is assumed, and start with 1 or 2 floors.

**Scope limit:** only business buildings (Group E-I) up to 60 m are coded. For any other occupancy the tool stops. Do not
relabel a hospital, school, hotel, flat or data centre as an office to get past it. Read "Other occupancies" in
`references/codes.md` and tell the user what has to be added first.

## 2. Set up the project

Make `mep-projects/<name>/building.json` (format: `references/schema.md`; working sample: `examples/office-2f/`). Then:

    python3 SKILL/scripts/mep.py basis mep-projects/<name>

Read the notes it prints. Show the user the protection level, fire tank, pump and open notes in a few lines.

Then write `mep-projects/<name>/zones.md`: the ceiling-void levels and shaft positions each discipline may use. Designers
work at the same time, so this file is what prevents most clashes. Start from the zoning table in `references/disciplines.md`
and check that it fits under the beams. If it does not fit, tell the user before drawing anything.

## 3. Design: five agents in parallel

Send five Agent calls **in one message**: `hvac`, `cooling`, `plumbing`, `fire`, `electrical`. A user who asked for this skill
has asked for these agents. If they want it cheaper, or there is no Agent tool, do the five jobs yourself one after another.

Prompt for each:

> You are the {discipline} designer. Project folder: {absolute path}. Read building.json, basis.json and zones.md there, then
> {SKILL}/references/schema.md and the "{discipline}" and "All designers" parts of {SKILL}/references/disciplines.md.
> Write a generator script design/{discipline}.py that writes design/{discipline}.json. Do not edit any other file.
> Stay inside your zones. Run `python3 {SKILL}/scripts/mep.py check {path}` only to see SCHEMA and your own issues; other
> disciplines may be unfinished. Report in under 150 words: what you designed, sizes assumed without calculation, open questions.

## 4. Check and review

    python3 SKILL/scripts/mep.py check mep-projects/<name>

This writes `reports/round-N.md` and `.json`. Then start one reviewer agent:

> You are the reviewer. You did not design this and you do not edit design files. Read reports/round-{N}.json, building.json,
> zones.md, the design files and {SKILL}/references/codes.md. Do the "Reviewer" list in {SKILL}/references/disciplines.md.
> Write reports/review-{N}.md: each finding with element ids, the clause or "engineering judgement", and which discipline fixes it.
> Do not repeat what the script already lists. Do not quote a clause you have not read in codes.md or the standard itself.

## 5. Fix rounds

Send each discipline only its own issues (`fix_owner`) plus the reviewer's points for it. Continue the same agents with
SendMessage where possible. Then go back to step 4.

- The script gives each clash one owner, so two designers do not both move. Gravity drains stay, then ducts, then sprinklers.
- Fix the design, never the checker. Do not raise `connects`, `standalone`, `drop`, `sprinkler_exempt` or `fire_separated`
  to silence an issue. Set them only when they are true of the building.
- Do not change `building.json` to make an issue go away. If the building itself is the problem, ask the user.
- Stop at 0 errors with no open reviewer findings, or after 6 rounds, or when two rounds bring no progress. In the last two
  cases report what is left and why.

## 6. Deliver

    python3 SKILL/scripts/mep.py view mep-projects/<name>

Give the user `view.html` (one offline file) and the last report. State:
- rounds run, issues found in round 1, issues left;
- the code edition used and whether the bye-law is confirmed;
- values assumed without calculation;
- what was **not** checked (listed at the end of each report);
- that a licensed MEP and fire consultant must check and sign it.

Zero errors means "no fault found by these checks". Never call it "code compliant" or "approved".

## Changing the tool

After any edit to `scripts/mep.py` run `python3 -m unittest discover -s tests` from this folder. A new code value needs its clause
in `references/codes.md`, read from the standard, not from a blog or memory.
