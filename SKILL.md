---
name: hardware-pcb-design
description: Use when designing, reviewing, calculating, simulating, laying out, routing, verifying or manufacturing any electronics or PCB, from a hobby board to an industrial product — KiCad 10 schematics and layouts, part selection, power, protection and surge, stackup, custom DRU, ERC/DRC, FreeRouting, enclosures and stickers, BOM/CPL for any fab, KiCad MCP automation, or answering a hardware design review.
---

# Hardware & PCB Design

## Overview

This skill holds methods, not preferences. It has no default company, part, fab, voltage or machine. Those come from the
user, the project files and a [project profile](profiles/README.md).

```
CALCULATE FROM SOURCED DATA. VERIFY WITH ERC, DRC AND THE NETLIST.
NO LAB "PASS" WITHOUT A PHYSICAL MEASUREMENT.
```

## Start Here

1. **Read the project first:** its `AGENTS.md`/`README`, requirements and mechanical contract. Their rules take precedence over this skill.
2. **Find the profile:** `python3 <skill-dir>/scripts/project_profile.py find <project>`. Load the profile it names and only the files needed for the phase. If none fits, ask the short questions in [profiles/README.md](profiles/README.md) that change the design, then offer to create `pcb-profile.md`. For a quick question or a review, state the assumptions instead. **Never use a profile that did not match.**
3. **Find the tools:** `python3 <skill-dir>/scripts/detect_tools.py`. Use the paths and versions it prints. `<kicad-python>` in the references means the interpreter that has `pcbnew`.
4. **Scale the work.** A small board needs the same checks with less paperwork.

## Engineering Decisions

Derive each answer from the project. The numbers are common starting points.

| Question | Decide from | Usual result |
| :--- | :--- | :--- |
| Which clearance and creepage? | Highest working and transient voltage, insulation type, pollution degree, overvoltage category, altitude, product standard | Fab minimum inside a low-voltage domain. The safety analysis sets every barrier. Several domains: start from the strictest |
| How many layers? | Switching regulator beside an MCU, RF or analog; clocks from about 10 MHz; controlled impedance; QFN/BGA fan-out; isolation; EMC target | Any of these: 4 layers or more with a solid ground beside the signal layer. None: 2 layers with solid ground on the back |
| One ground or split? | A real isolation barrier, or a very low-level DC measurement | One solid ground with separate placement zones. Split only at the barrier, with no crossing tracks |
| Which part? | Computed worst-case need, then the datasheet of the exact MPN, then price, stock and assembly | At least two candidates compared, with the margin written down |
| Which protection? | Test level and source impedance of each port, clamp voltage at the real current, weakest part behind it | See the method in `schematic-and-components.md` section 2 |
| Manual route or autoroute? | Hot loop, protection path, pairs, RF, crystal, fast clocks, mains, sensitive analog | Route and lock these by hand. An autorouter may do the rest on the outer layers |

## Progressive Disclosure Routing Table

Load ONLY files needed for active phase:

| Reference / Tool | Scope |
| :--- | :--- |
| [references/workflow-repo-and-qa.md](references/workflow-repo-and-qa.md) | Repo layout, `${KIPRJMOD}`, 7 phases, reused-content checklist, `REQ->AC`, `PENDING`. |
| [references/design-evidence.md](references/design-evidence.md) | Research and exact MPNs, pin mapping and worst-case calculations, placement acceptance, fab profiles and final silkscreen. Read the sections for the active phase. |
| [references/schematic-and-components.md](references/schematic-and-components.md) | Real-wired sheets, ERC/`PWR_FLAG`, protection and part selection by calculation, UVLO, MLCC/XTAL/buses, derating, EMC/mains/STO. |
| [references/pcb-stackup-routing-si-pi.md](references/pcb-stackup-routing-si-pi.md) | Return paths, 2L/4L/6L, GND moat, placement, SMPS/QFN, IPC-2221/IEC 62368-1, pours. |
| [references/placement-optimization.md](references/placement-optimization.md) | Phase 2: floorplan order, top/bottom choice, isolator corridor, heat, measurable Gate 2 checks. |
| [references/kicad10-rules-and-routing.md](references/kicad10-rules-and-routing.md) | Build the project ruleset and net classes, `.kicad_dru` syntax, FreeRouting workflow and its limits. |
| [references/cad-enclosure-and-sticker.md](references/cad-enclosure-and-sticker.md) | Choosing a case, `case.py`, `kicad_to_cad()`, Z-stackup, bosses, sealing, `checks.json`, `sticker.py`. |
| [references/manufacturing-dfm-dft-docs.md](references/manufacturing-dfm-dft-docs.md) | Synced Gerber/ZIP/BOM/CPL/`SMT_Orientation_Audit`, `Qty FIT==CPL`, DFM/DFT, docs. |
| [references/kicad-mcp-and-toolchain.md](references/kicad-mcp-and-toolchain.md) | `kicad-cli` commands, Python packages, MCP tools and the ones that fail, `save_board`/`reload_board`/`refill_zones`. |
| [references/analysis-and-review.md](references/analysis-and-review.md) | Sourced numbers, transient simulation, one-failed-part, surge per port, flash life and power cuts, testing the model, answering a review. |
| [profiles/README.md](profiles/README.md) | Project profile: lookup order, questions for a new project, how to add one. |
| [scripts/project_profile.py](scripts/project_profile.py), [scripts/detect_tools.py](scripts/detect_tools.py) | Find, create and check the profile. Report installed tools and versions. |
| [scripts/pcb_calc.py](scripts/pcb_calc.py) | Physics CLI (`trace-width`, `via`, `crystal`, `i2c`, `clearance`, `power`, `impedance`, `critical-length`; `--help`). |
| [scripts/pin_map.py](scripts/pin_map.py) | Check reviewed pin/net and exact-MPN assertions against KiCad XML netlist. |
| [scripts/silk_refdes.py](scripts/silk_refdes.py) | Places and checks references and sourced function names: overlap, merged codes, ownership, row patterns, washers, reading direction. |
| [scripts/placement_audit.py](scripts/placement_audit.py) | Local density, tight gaps, parts without 3D model, before/after: moved parts and every connection that got longer. |
| [references/layout-automation.md](references/layout-automation.md) | Modes, classification, density causes, refine objective and weights, self-review, test map. Read before any revision. |
| [scripts/layout.py](scripts/layout.py) | Entry point: `--mode review/label/placement/full`, A/B/C versions, mode limits, self-review, renders, heat maps. |
| [scripts/classify.py](scripts/classify.py) | Function and mobility (LOCKED/CRITICAL/RESTRICTED/PREFERRED_POSITION/FLEXIBLE) from nets, classes, pins. |
| [scripts/density.py](scripts/density.py) | Local density per side and layer, pinch (crowding) vs cover (size), cause per crowded window. |
| [scripts/placement_refine.py](scripts/placement_refine.py) | Logged small moves that fix a measured problem; rows respaced as rows; no side change. |
| [scripts/rebalance.py](scripts/rebalance.py), [scripts/grow.py](scripts/grow.py) | Crowded side: move small parts to the free side; if that cannot reach the target, grow outline and spread (unrouted only). |
| [scripts/board_diff.py](scripts/board_diff.py) | Stable-identity diff by origin (placement, nets, routing, silk) and mode enforcement. |
| [scripts/test_silk_refdes.py](scripts/test_silk_refdes.py), [scripts/test_layout.py](scripts/test_layout.py), [scripts/test_restructure.py](scripts/test_restructure.py), [scripts/test_profile.py](scripts/test_profile.py) | Regression tests (synthetic boards). Run after any change; add a case per missed finding. |

## 7-Phase Pipeline & Quality Gates

For an existing-board review, run the checks for the requested phase and document any missing upstream evidence. A review-only request may create reports and plots and leaves source files untouched. Run routing only when requested.

For a new design, complete phases in order and use fresh evidence before advancing:

0. **Bootstrap and research:** Find or create the project profile. Record requirements, power tree, interface states, safety basis, fab and assembly process, and mechanical contract before drawing. Set acceptance tests in `verification.md` → **Gate 0:** assumptions and open requirements that affect the design are visible, and lab checks are `PENDING`.
1. **Schematic:** Compare viable exact MPNs, verify datasheet → symbol pin → footprint pad → expected net, document worst-case margins and part choices. Use readable local wires and hierarchical interfaces → **Gate 1:** reviewed pin map matches the exported netlist, PDF readable, ERC findings resolved and exclusions documented. Apply the project ruleset.
2. **Placement:** Lock mechanical anchors and plan current loops, return paths, isolation, thermal paths and routing. Compare viable layouts with evidence for assembly, inspection, probe, rework and enclosure access → **Gate 2:** geometric and project-specific constraints pass. Physical automation requires an unrouted board.
3. **Routing:** Pre-route/Lock critical nets → FreeRouting (`F/B.Cu`, `+0.02mm` guard) → 45° hygiene, `Remove islands: Always` → **Gate 3:** `kicad-cli pcb drc --refill-zones --save-board --schematic-parity` (`0` errors/unconn/parity/DRU).
4. **CAD & Sticker:** When the product has an enclosure: parametric `case.py` (`0.00 mm` datum) + 1:1 `sticker.py` (no PCB Rev) → **Gate 4:** `checks.json` `100%` B-Rep, `0.0 mm³` interference, watertight STLs.
5. **PCBA Fab:** Sync Gerbers, BOM, CPL and assembly drawing to the same revision and variant → **Gate 5:** fitted references traceable, final silk legible and unclipped, and orientation checked against exact parts and CPL.
6. **Docs & PR:** Sync READMEs/`CHANGELOG.md`/`verification.md` → **Gate 6:** Clean PR (no `*.dsn`/`*.ses`/`tmp-*`/scratch).
7. **Lab Bring-Up:** Bench power-on, thermal, Hi-Pot, EMC, fit → **QA Law:** Lab rows stay **`PENDING`** until measured.

## DO / DON'T Rationalization Table & Red Flags — STOP

| Shortcut (DON'T) | Engineering Reality (DO) |
| :--- | :--- |
| Net-label soup | Wire local circuit paths visibly. Use hierarchy and buses where they help the reader. Verify expected nets against the export. |
| Guess trace, via or capacitor values | Use reviewed calculations and exact component data, with tolerances, worst-case conditions and margins. |
| `via_hole` / `A.Layer==B.Layer` in DRU | KiCad 10 compile error. Use `hole_size`; omit `A.Layer==B.Layer`. |
| FreeRouting hot-loop/TVS/diff-pair/AC | Wrecks EMI/Z0/creepage. Pre-route & lock critical nets first. |
| Expect `.dsn` to read `.kicad_dru` | `.dsn` ignores `.kicad_dru`. Set `+0.02mm` Net Classes + 4L keepouts. |
| Copy a part, level or distance from another board or an example | It was right for other voltages and loads. Calculate for this board and open the datasheet of the exact MPN. |
| Trust a rating written in a note, profile or this skill | Notes go stale and can be wrong. The datasheet decides. |
| Accept a simulation that always passes | Break a rule on purpose and check that the model reports it. |
| Print PCB Rev on casing/sticker | Breaks cross-rev reuse. Put Rev on `F.SilkS` only. |
| Claim lab `PASS` from ERC/DRC/B-Rep | CAD proves layout only. Keep lab tests `PENDING`. |
| Hide refdes without a locator | Make every fitted reference findable in the assembly drawing. Keep required marks on the board. Use explicit drawing locations to omit selected optional refdes. |
| "Labels do not overlap, so they are fine" | Codes can still read as one, or as the neighbour's. Use the merged and ownership checks, then look at the picture. |
| Re-place the whole board after a review | `layout.py --mode full`: A baseline, B text only, C logged moves. C only if valid and better than B. |
| "Looks tidier, so it is better" / a part changed side quietly | Every move needs a measured trigger and a fix; side change and rotation are violations unless decided and logged. |
| "Dense" judged from courtyard cover | Cover is part size. Use `pinch` and the cause per window; electrical and mechanical density is accepted. |
| Broken MCP tools / skip `save_board` | Some registered tools fail (v2.7.0: `add_zone`, `export_position_file` and 5 more); `save_board`→tool→`reload_board`. |

**Red Flags — STOP:** *"the usual part will do"*, *"skip Phase 0"*, *"labels faster"*, *"enough clearance"*, *"autoroute all"*, *"DRU covers DSN"*, *"mark lab PASS"*, or guessing MCP tool names.
