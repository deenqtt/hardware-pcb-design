# Changelog

## Unreleased

- **The core is now neutral.** Company rules, required parts, presets, enclosure families and workstation paths moved from
  `SKILL.md` and `references/` to a private team profile, which is not part of this repository. A team profile loads only
  for projects that match it.
- Added project profiles: `profiles/README.md`, a blank template and `scripts/project_profile.py` (`find`, `init`, `check`).
- Added `scripts/detect_tools.py`. Versions and paths are detected instead of assumed.
- Parts are now chosen by calculation and datasheet instead of a fixed list. EMC levels and safety distances come from the
  project's standards; the remaining numbers are marked as examples.
- Added `references/analysis-and-review.md`: transient simulation, one-failed-part, surge per port, flash life and power cuts,
  testing a model, and answering a review.
- Renamed `kicad10-presets-and-freerouting.md` to `kicad10-rules-and-routing.md`.
- **Corrected a wrong rating.** `SQJ461EP` was listed as -100 V. It is a -60 V part.
- Added a design workflow for requirements, exact part selection, pin map verification, placement checks, and final silkscreen review.
- Added a KiCad XML netlist checker for reviewed pin/net and MPN assertions.
- Protected input files from output aliasing. Physical placement modes now require unrouted boards, and label mode detects changes to pad geometry.
- Added explicit assembly drawing locations for optional silk reference omissions. Missing sourced function labels now fail the label check.
- Kept assembly height, tool access, polarity and pin 1 unverified until the relevant evidence is reviewed.
- Fixed circular outline growth and I²C windows without a valid E24 value.
- Documented Windows and Ubuntu installs for Codex, Claude Code and Antigravity, with explicit skill invocations and a read-only first test.

## 2026-12-22

First version under version control. Layout tools were built and hardened on a real 405-part board.

### Added
- `layout.py`: one pipeline with these modes:
  - `review` (measure only)
  - `label` (labels only; version B)
  - `placement` and `full` (refine; version C)
  - `rebalance` (version D)
  - `grow` (version E)

  Each version is measured, self-reviewed and compared with its input. Versions that change more than their mode
  allows are rejected.
- `classify.py`, `density.py`, `placement_refine.py`, `board_diff.py`, `placement_audit.py`.
- `rebalance.py`: moves small FLEXIBLE parts from the crowded side to the free side.
  - Checks: height limit per side, keepouts with a package filter, 0.6 mm from existing labels, proximity limits,
    isolation bands, wire slack.
  - Logs why each refused candidate was refused.
  - Reports the best result moving alone can reach and the board size needed to reach the target.
- `grow.py`: enlarges the outline and spreads the placement.
  - Edge-bound and locked parts near an edge keep their distance to the edge.
  - Proximity groups move as one block.
  - Isolation bands keep their width; their centre line follows the growth.
  - A settle step fixes new overlaps.
  - Routed boards are refused.
- Config key `proximity` (pad A, pad B, max mm), read by `grow` and `rebalance`.
- `install.sh`: links the skill for Claude Code, Codex and Antigravity.
- Tests T13–T57. Every test that comes from a real-board finding fails on the code before its fix.

### Fixed (each found on the reference board)
- Refine treated touching courtyards as legal and moved a part into another. The overlap area may no longer grow
  (T41).
- Only pad centres were checked against isolation bands, so a pad entered the band by 0.13 mm. The pad copper area
  is now checked (T42).
- Bidirectional TVS diodes were flagged for missing polarity marks (T43).
- `${KIPRJMOD}` 3D models were not found in review copies (T44).
- The rank order put soft label issues ahead of courtyard gaps. It now follows the priority list.
- Parts flipped to the other side made existing labels on that side ambiguous (T54).
- Growing the board scaled the isolation band wider, into pads that straddle it (T52, T55).
- Growing the board stretched TVS-to-terminal distance from 7 to 11.4 mm, and crystal and decoupling distances
  went past their limits too (T56, T57).

### Known limits
- `grow` moves mounting holes with the board, so the enclosure must change. That is the owner's decision.
- Rebalance alone cannot help much when most of the crowded side is locked or large parts. The report says so with
  numbers.
