---
name: hardware-pcb-design
description: Use when designing, reviewing, calculating, laying out, routing, verifying, or manufacturing GSPE electronics — KiCad 10 schematics, 2L/4L/6L PCBs, custom DRU, ERC/DRC, FreeRouting, Build123d CAD enclosures, 1:1 stickers, JLCPCB BOM/CPL, or KiCad MCP automation.
---

# Hardware & PCB Design

## Overview

Shortcuts in physics, isolation, stackup, CAD parity, or verification fail on the bench.

**Violating the letter of these rules is violating the spirit of these rules.**

```
NO PHASE SKIPPING, NO NET-LABEL SOUP, NO UNVERIFIED ERC/DRC/B-REP,
AND NO LAB "PASS" CLAIM WITHOUT PHYSICAL MEASUREMENTS
```

## Non-Obvious Engineering Decisions

```dot
digraph hardware_decisions {
    rankdir=TB;
    node [shape=box];

    preset_q [shape=diamond, label="Highest voltage / isolation?\n(Hybrid: highest + merge lower DRU)"];
    p_hv [label="380-750V -> P06 (2oz, 8mm)\n240VAC -> P04 (6.4mm, 2mm slot)"];
    p_mid [label="PoE/48V -> P03 (2.5mm)\n24V Iso -> P02 (2.4mm)"];
    p_lv [label="RF 50R -> P05 (3313 4L)\nSELV <=24V -> P01 (2L/4L)"];

    stackup_q [shape=diamond, label="SMPS+MCU, >=10MHz, RF/Z0,\nisolation, QFN/BGA, EMC?"];
    use_4l [label=">=4L GSPE: F/In1 GND/In2 PWR/B\n(HS on F.Cu; Hartley for EMC)"];
    use_2l [label="2L OK (0.60/0.30mm via)\nB.Cu solid GND"];

    gnd_q [shape=diamond, label="Galvanic/mains/PoE barrier\nor >=20-bit ADC?"];
    moat_gnd [label="4L Moat (0 crossings)\nor single ADC bridge"];
    solid_gnd [label="ONE Solid GND\nSpatial zoning"];

    route_q [shape=diamond, label="Hot-loop, TVS, diff-pair,\nRF, XTAL, >=10MHz, AC?"];
    manual_lock [label="Pre-Route & LOCK\nbefore .dsn export"];
    freeroute [label="FreeRouting (.dsn->.ses) F/B.Cu ONLY\n.kicad_dru guard: +0.02mm DSN netclass,\n4L keepouts, ignore PLANE_*"];

    preset_q -> p_hv [label="AC/HV"];
    preset_q -> p_mid [label="48V/Iso"];
    preset_q -> p_lv [label="RF/SELV"];
    stackup_q -> use_4l [label="yes"];
    stackup_q -> use_2l [label="no"];
    gnd_q -> moat_gnd [label="yes"];
    gnd_q -> solid_gnd [label="no"];
    route_q -> manual_lock [label="yes"];
    route_q -> freeroute [label="no"];
}
```

## Progressive Disclosure Routing Table

Load ONLY files needed for active phase:

| Reference / Tool | Scope |
| :--- | :--- |
| [references/workflow-repo-and-qa.md](references/workflow-repo-and-qa.md) | Repo, `pcb/rev-<x>/`, `${KIPRJMOD}`, 7 phases, boilerplate filter, `REQ->AC`, `PENDING`. |
| [references/design-evidence.md](references/design-evidence.md) | Research and exact MPNs, pin mapping and worst-case calculations, placement acceptance, fab profiles and final silkscreen. Read the sections for the active phase. |
| [references/schematic-and-components.md](references/schematic-and-components.md) | Real-Wired sheets, ERC/`PWR_FLAG`, UVLO, MLCC/XTAL/buses, BOM, banned parts, EMC/STO. |
| [references/pcb-stackup-routing-si-pi.md](references/pcb-stackup-routing-si-pi.md) | Return paths, 2L/4L/6L, GND moat, placement, SMPS/QFN, IPC-2221/IEC 62368-1, pours. |
| [references/placement-optimization.md](references/placement-optimization.md) | Phase 2: floorplan order, top/bottom choice, isolator corridor, heat, measurable Gate 2 checks. |
| [references/kicad10-presets-and-freerouting.md](references/kicad10-presets-and-freerouting.md) | 6 KiCad 10 presets (`.kicad_pro`/`.kicad_dru`), `hole_size`, FreeRouting v2.6.0 + `+0.02mm`. |
| [references/cad-enclosure-and-sticker.md](references/cad-enclosure-and-sticker.md) | `Build123d` `case.py`, `kicad_to_cad()`, Z-stackup, bosses, casings, `checks.json`, `sticker.py`. |
| [references/manufacturing-dfm-dft-docs.md](references/manufacturing-dfm-dft-docs.md) | Synced Gerber/ZIP/BOM/CPL/`SMT_Orientation_Audit`, `Qty FIT==CPL`, DFM/DFT, docs. |
| [references/kicad-mcp-and-toolchain.md](references/kicad-mcp-and-toolchain.md) | `kicad-cli` 10.0.9, `gspe-python`, 7 broken MCP tools, `save_board`/`reload_board`/`refill_zones`. |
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
| [scripts/test_silk_refdes.py](scripts/test_silk_refdes.py), [scripts/test_layout.py](scripts/test_layout.py), [scripts/test_restructure.py](scripts/test_restructure.py) | Regression tests (synthetic boards). Run after any change; add a case per missed finding. |

## Mandatory 7-Phase Hardware Pipeline & Hard Quality Gates

For an existing-board review, run the checks for the requested phase and document any missing upstream evidence. A review-only request may create reports and plots and leaves source files untouched. Run routing only when requested.

For a new design, complete phases in order and use fresh evidence before advancing:

0. **Bootstrap and research:** Record requirements, power tree, interface states, safety basis, fab and assembly process, and mechanical contract before drawing. Set acceptance tests in `verification.md` → **Gate 0:** assumptions and open requirements that affect the design are visible, and lab checks are `PENDING`.
1. **Schematic:** Compare viable exact MPNs, verify datasheet → symbol pin → footprint pad → expected net, document worst-case margins and part choices. Use readable local wires and hierarchical interfaces → **Gate 1:** reviewed pin map matches the exported netlist, PDF readable, ERC findings resolved and exclusions documented. Apply a reviewed project ruleset.
2. **Placement:** Lock mechanical anchors and plan current loops, return paths, isolation, thermal paths and routing. Compare viable layouts with evidence for assembly, inspection, probe, rework and enclosure access → **Gate 2:** geometric and project-specific constraints pass. Physical automation requires an unrouted board.
3. **Routing:** Pre-route/Lock critical nets → FreeRouting (`F/B.Cu`, `+0.02mm` guard) → 45° hygiene, `Remove islands: Always` → **Gate 3:** `kicad-cli pcb drc --refill-zones --save-board --schematic-parity` (`0` errors/unconn/parity/DRU).
4. **CAD & Sticker:** `Build123d` `case.py` (`0.00 mm` datum) + 1:1 `sticker.py` (no PCB Rev) → **Gate 4:** `checks.json` `100%` B-Rep, `0.0 mm³` interference, watertight STLs.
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
| `B0505S` SIP-4 / `GDT 90V` / `AOD403` | Banned: `B0505XT-1WR3` SMD, `2036-23-SM` 230V CM-only, `SQJ461EP`. |
| Print PCB Rev on casing/sticker | Breaks cross-rev reuse. Put Rev on `F.SilkS` only. |
| Claim lab `PASS` from ERC/DRC/B-Rep | CAD proves layout only. Keep lab tests `PENDING`. |
| Hide refdes without a locator | Make every fitted reference findable in the assembly drawing. Keep required marks on the board. Use explicit drawing locations to omit selected optional refdes. |
| "Labels do not overlap, so they are fine" | Codes can still read as one, or as the neighbour's. Use the merged and ownership checks, then look at the picture. |
| Re-place the whole board after a review | `layout.py --mode full`: A baseline, B text only, C logged moves. C only if valid and better than B. |
| "Looks tidier, so it is better" / a part changed side quietly | Every move needs a measured trigger and a fix; side change and rotation are violations unless decided and logged. |
| "Dense" judged from courtyard cover | Cover is part size. Use `pinch` and the cause per window; electrical and mechanical density is accepted. |
| Broken MCP tools / skip `save_board` | Avoid 7 broken v2.7.0 tools (`add_zone`, `export_position_file`); `save_board`→tool→`reload_board`. |

**Red Flags — STOP:** *"skip Phase 0"*, *"labels faster"*, *"enough clearance"*, *"autoroute all"*, *"DRU covers DSN"*, *"mark lab PASS"*, or guessing MCP tool names.
