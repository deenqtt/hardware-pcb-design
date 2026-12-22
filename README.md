# hardware-pcb-design

An agent skill for designing and checking PCBs in KiCad 10. It runs from Claude Code, Codex, Antigravity (`agy`) or
any agent that reads `SKILL.md` skills.

It covers the whole board flow: requirements, schematic, placement, routing, enclosure, manufacturing files and
lab bring-up. It ships two kinds of content:

- **Rules in `references/`.** The agent loads only the file for the current phase.
- **Python tools in `scripts/`.** These measure and improve a real `.kicad_pcb` file. They never guess.

`SKILL.md` is the entry point for agents. It holds the 7-phase pipeline, the quality gates and a routing table to
the references.

## What the tools do

| Tool | Purpose |
| --- | --- |
| `pcb_calc.py` | Physics calculator: trace width, vias, crystal load caps, I2C pull-ups, clearance, power, impedance, critical length. Run `--help`. |
| `layout.py` | Pipeline that produces review versions A/B/C/D/E of a board and measures each one. Modes: `review`, `label`, `placement`, `full`, `rebalance`, `grow`. |
| `classify.py` | Gives every part a role and a mobility class: LOCKED, CRITICAL, RESTRICTED, PREFERRED_POSITION or FLEXIBLE. |
| `density.py` | Courtyard cover and pinch maps for each side. |
| `silk_refdes.py` | Places reference designators. Labels must not overlap or be ambiguous, must read in one direction, and are found when hidden. |
| `placement_refine.py` | Small, logged moves that fix measured problems. Its hard rules: no new overlap, no pad in an isolation band, wire slack respected. |
| `rebalance.py` | Moves small parts from the crowded side to the free side. Checks part height, keepouts, labels, proximity rules and vias. |
| `grow.py` | Enlarges the board outline and spreads the placement. Edge connectors stay on their edge, proximity groups move as blocks, isolation bands keep their width. Unrouted boards only. |
| `board_diff.py` | Shows what changed between two boards and enforces what each mode may change. |
| `placement_audit.py` | Audits a placement: 3D models, polarity marks, part identity across versions. |

Each mode is explained in `references/layout-automation.md`.

## Requirements

- KiCad 10.0.x with its Python module `pcbnew` (tested with 10.0.9), and `kicad-cli` on `PATH`.
- Python 3.12 with `numpy`, `shapely` and `scipy` (tested with numpy 2.4, shapely 2.1, scipy 1.17).
- Optional:
  - FreeRouting 2.6 for autorouting;
  - `build123d` for the enclosure and sticker tools described in `references/cad-enclosure-and-sticker.md`.

`pcbnew` must be importable by the same `python3` that runs the scripts. On Linux, the system Python that KiCad
installs is usually the one to use.

## Install

Clone the repository once, then link it into each agent's skills folder:

```bash
git clone https://github.com/deenqtt/hardware-pcb-design.git ~/.agents/skills/hardware-pcb-design
./install.sh          # links it for Claude Code, Codex and Antigravity (only for the agents that are installed)
```

Every agent reads the same folder, so a `git pull` updates all of them at once.

## Use

From an agent, describe the PCB task. The skill triggers on KiCad, PCB, schematic, DRC and similar words.

The tools also run on their own:

```bash
cd scripts
python3 layout.py board.kicad_pcb --mode review --out review/       # measure only, change nothing
python3 layout.py board.kicad_pcb --mode full --out review/ --config layout.json --netlist board.net --render
python3 layout.py board.kicad_pcb --mode grow --out review/ --config layout.json --netlist board.net --render --3d
```

`layout.py` always writes new versions into `--out` and never overwrites the input board. Compare them using
`report.md` and the renders, then promote one yourself.

### Project config (`layout.json`)

All keys are optional. A project generates this file from its own data:

```json
{
  "functions": [],      "keepouts": [],
  "classes":   {"C217": {"mobility": "RESTRICTED", "reason": "..."}},
  "rebalance": {"max_height": {"B": 3.0}, "target": 0.45},
  "grow":      {"scale": 1.12},
  "proximity": [{"a": "C201.1", "b": "U201.6", "max": 4, "rule": "100 nF MCU"}]
}
```

## Develop

Layout:

```
SKILL.md              entry point for agents (keep it short: it is loaded on every trigger)
references/*.md       phase rules, loaded on demand
scripts/*.py          tools; scripts/test_*.py regression tests on synthetic boards
CHANGELOG.md          what changed and why
```

Run every test before each commit (about 1 minute):

```bash
cd scripts
python3 test_layout.py && python3 test_silk_refdes.py && python3 test_restructure.py
```

Tests are numbered (T13–T57). The test map is in `references/layout-automation.md`.

Ground rules that kept this skill honest:

1. **Fixes are generic.** Fix the tool, not the board in front of you. No project names or coordinates in
   `scripts/`. Project data goes in the project's config.
2. **Every bug found on a real board gets a regression test**, and the test must fail on the old code.
3. **Every move is logged with its reason.** A version that breaks a hard rule is rejected, not "mostly fine".
4. **Docs describe only what is implemented and measured.**
5. **Never route, and never mark a lab test PASS, without the owner's approval and a measurement.**

## Status

The skill was developed and validated on three real KiCad 10 boards. The reference case was a 12 DI / 6 DO
Ethernet I/O board with 405 parts on 4 layers, with a 2.5 mm isolation band. `CHANGELOG.md` records what was found
on that board and how each finding was fixed.
