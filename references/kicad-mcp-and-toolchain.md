# KiCad 10.0.9 Hybrid Toolchain & KiCad MCP Server Playbook (v2.7.0)

> **Zero-Hallucination Guarantee:** Every binary path, package version, CLI flag, and MCP tool signature in this reference is verified directly on the local Ubuntu workstation running **KiCad 10.0.9**, **`gspe-python` (Python 3.12.3)**, **Freerouting v2.6.0**, and **KiCAD-MCP-Server v2.7.0** (warmed up against `pcbnew 10.0.9`, 240 registered tool schemas). **NEVER guess or invent MCP tool names** — call `search_tools` or `list_tool_categories` for any tool not listed here.

**Contents:** [1. Verified Local Hybrid Toolchain](#1-verified-local-hybrid-toolchain) | [2. Hybrid Tool Synergy Matrix](#2-hybrid-tool-synergy-matrix) | [3. Broken MCP v2.7.0 Tools (NEVER CALL)](#3-broken-mcp-v270-tools--never-call) | [4. Critical Persistence, Reload & Zone Rules](#4-critical-persistence-reload--zone-rules) | [5. Stage-by-Stage Verified MCP Tool Catalog](#5-stage-by-stage-verified-mcp-tool-catalog) | [6. Quick Do This, Not That](#6-quick-do-this-not-that)

---

## 1. Verified Local Hybrid Toolchain

### 1.1 KiCad 10.0.9 & `kicad-cli` (Official Ground Truth & Hard Gates)

Installed binary: `/usr/bin/kicad-cli` (`10.0.9~ubuntu24.04.1`). Always use `kicad-cli` as the **authoritative CLI gate** for ERC, DRC, zone refill, and deterministic manufacturing exports.

```bash
# Run from pcb/rev-a/ (canonical paths match workflow-repo-and-qa.md & manufacturing-dfm-dft-docs.md)
# Gate 1 — Schematic ERC (0 violations, 0 exclusions) + Netlist + PDF + Design BOM
kicad-cli sch erc --severity-all --exit-code-violations --format json \
  -o out/rev-a-erc.json <project>.kicad_sch
kicad-cli sch export netlist --format kicadsexpr -o out/rev-a.net <project>.kicad_sch
kicad-cli sch export pdf -o schematic.pdf <project>.kicad_sch
# Design BOM.csv MUST retain DNP rows (e.g. R114 0R DNP); use --exclude-dnp ONLY for Fab BOM_JLCPCB_*.csv
kicad-cli sch export bom \
  --fields "Reference,Value,Footprint,QUANTITY,DNP,MPN,LCSC,BOM_Note" \
  --labels "Refs,Value,Footprint,Qty,DNP,MPN,LCSC,BOM_Note" \
  -o BOM.csv <project>.kicad_sch

# Gate 3 — PCB DRC with KiCad 10 Zone Refill + Parity + All Track Errors
# NOTE: KiCad 10 flag is `--refill-zones` (NOT `--refill-all-zones`)!
kicad-cli pcb drc --refill-zones --save-board \
  --all-track-errors --schematic-parity \
  --severity-all --format json --exit-code-violations \
  -o rev-a-drc.json <project>.kicad_pcb

# Gate 5 — Deterministic Manufacturing Exports (run against saved, filled .kicad_pcb)
kicad-cli pcb export gerbers -o out/gerber/ \
  --layers "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.SilkS,B.SilkS,Edge.Cuts" \
  --subtract-soldermask --precision 6 --check-zones <project>.kicad_pcb
kicad-cli pcb export drill -o out/gerber/ --format excellon \
  --excellon-units mm --drill-origin absolute --excellon-separate-th \
  --generate-map --generate-report <project>.kicad_pcb
kicad-cli pcb export pos -o out/pos-raw.csv --format csv --units mm \
  --side both --exclude-dnp <project>.kicad_pcb
kicad-cli pcb export ipcd356 -o out/gerber/<project>.d356 <project>.kicad_pcb
kicad-cli pcb export step -o out/<project>.step --subst-models --no-dnp --force <project>.kicad_pcb
kicad-cli pcb export pdf -o out/pcb-layers/ --mode-multipage \
  --layers "F.Cu,In1.Cu,In2.Cu,B.Cu,F.SilkS,B.SilkS,F.Fab,Edge.Cuts" \
  --subtract-soldermask <project>.kicad_pcb

# Visual Inspection — 3D Raytraced Top/Bottom PNG Renders
kicad-cli pcb render --side top --width 1920 --height 1080 --quality high \
  --use-board-stackup-colors -o out/PCB-Front.png <project>.kicad_pcb
kicad-cli pcb render --side bottom --width 1920 --height 1080 --quality high \
  --use-board-stackup-colors -o out/PCB-Back.png <project>.kicad_pcb
```

> **Note:** `kicad-cli pcb export` does **not** include Specctra `.dsn`/`.ses`. Use `gspe-python` (`pcbnew.ExportSpecctraDSN` / `pcbnew.ImportSpecctraSES`) or KiCad MCP (`export_dsn` / `import_ses`) for FreeRouting I/O.

### 1.2 `gspe-python` (Unified PCB, CAD 3D & Sticker Environment)

Wrapper: `~/.local/bin/gspe-python` $\to$ `~/.venvs/gspe-pcb/bin/python` (**Python 3.12.3**).

| Domain | Verified Installed Packages | Notes & Mandatory Usage |
| :--- | :--- | :--- |
| **KiCad 10 PCB API** | `pcbnew` (`10.0.9`) | Supports `ExportSpecctraDSN`, `ImportSpecctraSES`, `ZONE_FILLER`, footprint/track/lock scripting, BOM/CPL/orientation audit. |
| **Schematic S-Expr** | `sexpdata` (`1.0.2`), `kiutils`, `kicad-skip` (`import skip`) | Deterministic **Real-Wired** KiCad 10 schematic builders & structural audits (`wires/labels`, junctions, net checks). |
| **3D Parametric CAD** | `build123d` (`0.15.0`, OpenCASCADE `nanocct`), `trimesh` (`5.2.5`), `shapely` (`2.2.0`) | Mandatory for `case.py` (`STEP`, `STL`, `checks.json`, watertight & `0.0 mm³` interference matrix). **`cadquery`, direct `OCP`, and `kipy` are NOT installed — always use `build123d`.** |
| **Sticker 1:1 & Docs** | `ezdxf` (`1.4.5`), `PIL` (`13.0.0`), `matplotlib` (`3.11.2`), `cairosvg` (`2.9.1`), `reportlab` (`5.1.3`), `svgwrite` (`1.4.3`), `pymupdf` (`2.3` / MuPDF `1.28.7`) | Use `import pymupdf` (not deprecated `fitz`). Generates 1:1 vector PDF/DXF + `≥200 DPI` PNG stickers, multiviews, and inspection previews. |
| **Scientific / Math** | `numpy` (`2.5.5`), `scipy` (`1.18.1`) | General engineering math & geometry projection. |

### 1.3 Freerouting (`v2.6.0`)

Wrapper: `~/.local/bin/freerouting` $\to$ `java -Xmx4g -jar ~/.kicad-mcp/freerouting.jar` (**v2.6.0**, build `2026-11-25`, OpenJDK `25.0.5.1`).

- **Verified CLI Flags:**
  - `--gui.enabled=false` — full headless CLI execution (**both `-de` and `-do` are required** in headless CLI mode)
  - `-de <design.dsn>` — load Specctra `.dsn`
  - `-do <output.ses>` — save routed Specctra `.ses` (or `.dsn`/`.scr`)
  - `-dr <design_rules.rules>` — optional external rules file
  - `-mp <number_of_passes>` — max auto-routing passes
  - `-mt <number_of_threads>` — thread-pool size (default: logical cores - 1)
  - `-is <sequential|prioritized>` — item-selection strategy for route optimization
  - `--router.autorouter.ignore_net_classes <classes>` — ignore listed net classes during autorouting (e.g. `PLANE_GND,PLANE_PWR`)
  - `-l <en|de|zh>` — locale; `-di <dir>` — default directory; `-h` — help
- **Verified v2.6.0 CLI Traps:**
  - **NEVER run `freerouting --version`** — it is an unrecognized argument and causes Freerouting to load `tutorial_board.dsn` interactively and hang. Use `freerouting -h` to check version/flags.
  - **`-inc` is absent from v2.6.0 `-h` and DEPRECATED** in favor of **`--router.autorouter.ignore_net_classes`** (e.g. `--router.autorouter.ignore_net_classes PLANE_GND,PLANE_PWR`).
  - Always invoke FreeRouting **only after** manual pre-routing and `(locked yes)` on all critical nets (see `references/kicad10-presets-and-freerouting.md`).

### 1.4 Auxiliary Local Tools & `scripts/pcb_calc.py`

- **Verified Auxiliary Binaries:** `gerbv` (`/usr/bin/gerbv`, Gerber visual/layer verification), `arm-none-eabi-gcc` (`13.2.1` at `~/.local/bin/arm-none-eabi-gcc`), `gcc` (`13.3.0`).
- **Deterministic Engineering Calculator:** `gspe-python <skill-dir>/scripts/pcb_calc.py <subcmd> --help` (pure Python stdlib, verified 100% pass under both `gspe-python` and `python3`). Run `--help` on any subcommand for exact flags:

| Subcommand | Engineering Calculation Covered |
| :--- | :--- |
| `trace-width` | IPC-2221 external/internal trace width, fab floor check, copper DC resistance, `V_drop`, and power loss. |
| `via` | IPC-2152 cylindrical via ampacity (70% derated budget), DC resistance, Bogatin inductance, parallel via count, and $\lambda/20$ stitching spacing. |
| `crystal` | Load capacitors $C_1/C_2$ (E12/E24 C0G/NP0) + ST AN2867 $g_{m,\text{crit}}$ ($\ge 5\times$ safety factor), $R_{\text{ext}}$ starting estimate, drive level. |
| `i2c` | TI SLVA689 / NXP UM10204 $R_{\min}$ / $R_{\max}$ bounds and E24 recommendation (`sm` 100k, `fm` 400k, `fm+` 1M). |
| `clearance` | IPC-2221B Table 6-1 (B1/B2/B4/A6/A7) with `--vclamp` / `--ac-rms` peak handling + IEC 62368-1 mains & air-slot guidance. |
| `power` | 4 modes (`--mode`): `ldo` (thermal $T_J$ + dropout), `buck` ($L$, $\Delta I_L$, $I_{\text{peak}}$, $I_{\text{sat}}$, thermal, dual-supply UVLO), `divider` (E96 synthesis/analysis), `led`. |
| `impedance` | Hammerstad-Jensen microstrip & Wadell diff-pair solver/calculator with presets (`jlc-7628`, `jlc-3313`, `jlc-6l-3313`, `2l-1.6mm`) or custom `h`/`er`/`oz`. |
| `critical-length` | Propagation velocity $v_p$, $t_{pd}$, knee frequency $f_{\text{knee}}$, conservative $l_{\text{crit}}$ (1/6 & 1/4 rules), and series termination gate. |

---

## 2. Hybrid Tool Synergy Matrix

Choose the exact tool per task — never duplicate work or fight tool limitations:

| Task / Phase | Primary Tool | Secondary / Companion | Why |
| :--- | :--- | :--- | :--- |
| Quantitative sizing (trace, via, XTAL, I2C, HV, buck, Z0) | `gspe-python scripts/pcb_calc.py` | — | Deterministic stdlib math, zero mental-math errors. |
| Part search, JLCPCB Basic/LCSC lookup, symbol/footprint discovery | **KiCad MCP v2.7.0** | Local KiCad 10 libs | Direct indexed queries across local libs, PartReel, JLCPCB DB, Digi-Key. |
| Multi-sheet KiCad 10 schematic build | **`gspe-python`** (`sexpdata`/`kiutils`) | **KiCad MCP** (`batch_list_symbol_pins`, `lint_offgrid`, `get_schematic_view`) | Check grid alignment, trace local circuit paths, then verify the exported netlist against the reviewed pin map. |
| Official ERC & Netlist Parity (Gate 1) | **`kicad-cli 10.0.9`** (`sch erc`, `sch export netlist`) | **KiCad MCP** (`find_orphaned_wires`, `list_floating_labels`) | `kicad-cli` is the authoritative zero-violation signoff gate. |
| Interactive placement, courtyard/clearance checks, snapshots | **KiCad MCP v2.7.0** | **`gspe-python`** (`pcbnew`) for exact datum locking | MCP excels at `snapshot_project`, `check_courtyard_overlaps`, `get_ratsnest`, `get_board_2d_view`. |
| Pre-route & lock critical nets, Specctra DSN/SES, post-route cleanup | **`gspe-python`** (`pcbnew 10.0.9`) + **`freerouting v2.6.0`** | **KiCad MCP** (`route_pad_to_pad`, `add_rule_area`) | `pcbnew` enforces `(locked yes)` and DSN/SES deterministically; `freerouting` routes remaining digital nets cleanly. |
| Official Zone Refill & DRC Signoff (Gate 3) | **`kicad-cli 10.0.9`** (`pcb drc --refill-zones --save-board`) | **KiCad MCP** (`refill_zones`, `query_zones`, `get_drc_violations`) | `kicad-cli` guarantees atomic refill + parity + all-track-error exit code `0`. |
| 3D Enclosure CAD (`case.py`) & 1:1 Sticker (`sticker.py`) (Gate 4) | **`gspe-python`** (`build123d`, `trimesh`, `ezdxf`, `PIL`, `matplotlib`) | — | OpenCASCADE B-Rep validation (`100%`) and `0.0 mm³` interference matrix. |
| Manufacturing Pack, BOM/CPL/Orientation Audit & Renders (Gate 5) | **`kicad-cli 10.0.9`** + **`gspe-python`** + `gerbv` | **KiCad MCP** (`export_sch_bom`, `export_pos`, `export_gerbers`) | Synchronizes `out/gerber/`, ZIP, and `manufacturing/rev-x/` atomically with `Qty FIT == CPL rows`. |

> **Cross-Tool Coexistence Rule:** If a board is open in KiCad MCP and you run an external `gspe-python` (`pcbnew`), `kicad-cli --save-board`, or `freerouting` SES import on `.kicad_pcb`, **ALWAYS call `save_board` BEFORE the external script and `reload_board` IMMEDIATELY AFTER** (or call `close_project` beforehand).

---

## 3. Broken MCP v2.7.0 Tools — NEVER CALL

Verified directly against `~/Documents/KiCAD-MCP-Server/python/kicad_interface.py` (v2.7.0). These **7 registered MCP tools fail in live execution**:

| Broken / Unrouted Tool | Live Bug (v2.7.0) | Verified Working Replacement |
| :--- | :--- | :--- |
| `add_zone` | Unrouted in Python (`Unknown command`) | **`add_copper_pour`** + **`refill_zones`** (or `pcbnew` / `kicad-cli --refill-zones`) |
| `export_position_file` | Unrouted in Python (`Unknown command`) | **`export_pos`** or **`kicad-cli pcb export pos`** |
| `export_vrml` | Unrouted in Python (`Unknown command`) | **`export_3d_cli`** (`format="vrml"`) or **`export_3d`** or `kicad-cli pcb export vrml` |
| `route_differential_pair` | Schema/Python param mismatch (`Missing parameters`) | **`create_netclass`** (`diffPairWidth`, `diffPairGap`, `nets`) + parallel **`route_trace`** |
| `add_component_annotation` | Unrouted in Python (`Unknown command`) | **`add_board_text`** or **`move_footprint_text`** |
| `group_components` | Unrouted in Python (`Unknown command`) | **`hierarchical_place`** or **`batch_move_components`** |
| `replace_component` | Unrouted in Python (`Unknown command`) | **`edit_schematic_component`** + **`sync_schematic_to_board`**, or **`delete_component`** + **`place_component`** |

Also note **`add_layer`**: manages copper layers ONLY (`type: "copper"` or `"signal"`, rejects `"technical"`/`"user"`; `number` is 1-based inner ordinal `1 = In1.Cu`, `2 = In2.Cu`).

---

## 4. Critical Persistence, Reload & Zone Rules

1. **Always Check Backend & Checkpoint First:** Call `get_backend_state` at session start. `create_project` pins to `swig`; `open_project` pins to `ipc` ONLY if live KiCad GUI already holds the exact same `.kicad_pcb`. Call `snapshot_project` before major milestones and `close_project` before manual GUI editing.
2. **12 Non-Auto-Saving Board Mutations (MUST call `save_board`!):**
   These MCP tools mutate `self.board` in memory **WITHOUT auto-saving to disk**:
   `set_board_size`, `set_design_rules`, `create_netclass`, `assign_net_to_class`, `align_components`, `duplicate_component`, `edit_component`, `place_component_array`, `suggest_placement` (when `apply=true`), `add_gnd_stitching_vias`, `copy_routing_pattern`, `modify_trace`.
   Meanwhile `run_drc`, `get_drc_violations`, `get_board_2d_view`, `export_gerbers`, `export_drill`, `export_pos`, `export_3d_cli`, `export_ipc2581`, `export_odb`, and `export_ipcd356` all read the **SAVED `.kicad_pcb` on disk** via `kicad-cli`.
   **Rule:** ALWAYS call **`save_board`** before `run_drc`, `get_board_2d_view`, any `export_*`, or any external `gspe-python`/`kicad-cli` command.
3. **4 File-Based Board Tools Bypass Memory (MUST wrap with `reload_board`!):**
   `hierarchical_place`, `add_rule_area`, `set_board_origin`, and `sync_board_from_netlist` edit `.kicad_pcb` directly on disk without refreshing in-memory SWIG state.
   **Rule:** ALWAYS execute **`save_board` $\to$ `<file-based tool>` $\to$ `reload_board`**.
4. **Zones Are NEVER Auto-Filled & MCP `run_drc` Does NOT Refill Zones:**
   `add_copper_pour` leaves zones unfilled, and MCP `run_drc` does not pass `--refill-zones`.
   **Rule:** ALWAYS execute **`save_board` $\to$ `refill_zones` $\to$ `query_zones` (verify filled) $\to$ `save_board`** BEFORE `run_drc` or `export_gerbers` — or run official Gate 3 via **`kicad-cli pcb drc --refill-zones --save-board ...`** followed by `reload_board`.
5. **Two Schematic Parsers (`kicad-cli` = Truth, `kicad-skip` = Editor):**
   `run_erc`, `generate_netlist`, `export_netlist`, and `get_schematic_view` use `kicad-cli 10.0.9` (ground truth). If `kicad-skip` fails with `flatSymbols` on SnapEDA/SamacSys symbols, run **`repair_flat_symbols(path, dryRun=false)`**.
6. **Coordinate Systems, Grids & Mandatory `unit: "mm"`:**
   - Symbol libraries (`batch_list_symbol_pins`, `create_symbol`): **Y-up**, pre-rotation.
   - Schematics (`get_schematic_pin_locations`) & PCBs: **Y-down**, mm. (CAD 3D is **Y-up** centered at board datum: `CAD_X = kx - BOARD_CENTER_X`, `CAD_Y = BOARD_CENTER_Y - ky`.)
   - Schematic grid = **1.27 mm (50 mil)** (place symbol origins on 2.54 mm multiples). ERC coordinates report in **mm/100**.
   - **Always pass `unit: "mm"`** on `set_board_size` and position/params of `add_board_outline`, `add_board_text`, `add_mounting_hole`, `place_component`, `move_component`, `place_component_array`.
7. **Production BOM & CPL Traps:**
   - `export_bom` reads PCB footprints ONLY (drops `MPN`, `LCSC`, `Manufacturer`, `DNP`). **ALWAYS use `export_sch_bom(excludeDnp=true)`** or `kicad-cli sch export bom`.
   - Use **`export_pos`** (NOT broken `export_position_file`). For GSPE PCBA where fab assembles THT parts alongside SMT, **do NOT set `smdOnly=true`** — omit it (or post-process via `gspe-python`) so **`Total Qty FIT == CPL row count`** holds strictly (excluding mounting holes `H1..Hn`, fiducials, net-ties, and DNP).
8. **Deleting Wired Schematic Parts:** Always pass `deleteAttachedLabels: true` to `delete_schematic_component` to prevent orphaned `label_dangling` ERC errors.

---

## 5. Stage-by-Stage Verified MCP Tool Catalog

*Notation: `param*` = required. Every tool below exists verbatim in `~/.gemini/antigravity-cli/mcp/kicad/*.json` (v2.7.0).*

### Stage 0: Session, State & Safety Checkpoints
- `get_backend_state` — inspect active backend (`swig`/`ipc`), loaded paths, dirty state.
- `check_kicad_ui` / `launch_kicad_ui(projectPath, autoLaunch)` — check/launch KiCad 10 GUI.
- `open_project(filename*)` / `open_board(boardPath*)` / `reload_board(boardPath)` / `close_project(save, force)`.
- `is_dirty` — check unsaved edits or external disk modification.
- `save_project(path, force)` / `save_board(boardPath, force)` / `save_as(boardPath*, force)` / `discard_or_reload(boardPath)`.
- `snapshot_project(step*, label*, prompt)` — built-in project checkpoint into `<project>/snapshots/`.
- `get_project_info` / `list_tool_categories` / `get_category_tools(category*)` / `search_tools(query*)`.

### Stage 1: Sourcing, Libraries & Custom Parts
Order: local KiCad 10 / `${KIPRJMOD}` libs $\to$ PartReel registry $\to$ JLCPCB `Basic` parts $\to$ Digi-Key stock $\to$ custom symbol/footprint last.
- Local libs: `search_symbols(query*, library, limit)`, `list_symbol_libraries`, `list_library_symbols(library*)`, `get_symbol_info`, `search_footprints(search_term*, library, limit)`, `list_libraries`, `list_library_footprints`, `get_footprint_info`.
- PartReel registry: `search_parts_registry(query*, category, limit)` $\to$ `get_registry_part(id*)` $\to$ `download_registry_part(id*, format*, dest_dir*)`.
- JLCPCB / LCSC: `download_jlcpcb_database`, `get_jlcpcb_database_stats`, `search_jlcpcb_parts(query, package, library_type, in_stock)` (**prefer `library_type="Basic"`**), `get_jlcpcb_part(lcsc_number*)`, `suggest_jlcpcb_alternatives(lcsc_number*)`, `enrich_datasheets(schematic_path*)`, `get_datasheet_url(lcsc*)`.
- Digi-Key: `digikey_test_connection`, `digikey_search_parts(keywords*)`, `digikey_check_library_availability(libraryPath*)`.
- Custom / repair: `create_symbol`, `validate_symbol_library(libraryPath*, runKicadCli)`, `register_symbol_library`, `create_footprint`, `register_footprint_library`, `add_footprint_3d_model`, `repair_flat_symbols(path*, dryRun)`, `set_symbol_pin_type`, `find_duplicate_symbols`.

### Stage 2: Schematic Creation, Wiring & Verification
1. Create: `create_project(name*, path*)`, `create_schematic(name*, path)`, `add_hierarchical_sheet` / `create_hierarchical_subsheet`, `add_schematic_hierarchical_label`, `add_sheet_pin`.
2. Inspect pins BEFORE wiring: `list_symbol_pins(symbol*)` / `batch_list_symbol_pins(symbols*)`.
3. Place & wire (prefer pin-snapped calls or `gspe-python` real-wired builder — never guess XY):
   - Batch: `batch_add_and_connect(schematicPath*, components*, labelType)` or `batch_add_components` + `batch_connect`.
   - Manual: `add_schematic_component` $\to$ `get_schematic_pin_locations(schematicPath*, reference*)` $\to$ `add_schematic_wire` / `add_schematic_net_label(schematicPath*, netName*, componentRef, pinNumber)` / `connect_to_net` / `connect_passthrough`.
   - Properties & unused pins: `edit_schematic_component` / `batch_edit_schematic_components` (`MPN`, `LCSC`, `Footprint`, `BOM_Note`), `add_no_connect` / `batch_add_no_connects`, place `power:PWR_FLAG` on external/post-passive rails.
4. Schematic QA & Gate 1:
   - `annotate_schematic(schematicPath*)`
   - `validate_schematic(schematicPath*, runKicadCli=true)`
   - `lint_offgrid(schematicPath*, fix=true)` (1.27 mm grid)
   - `find_orphaned_wires(schematicPath*)`, `find_wires_crossing_symbols(schematicPath*)`, `list_floating_labels(schematicPath*)`, `find_overlapping_elements(schematicPath*)`
   - Optional cosmetic: `lint_schematic_cosmetic`, `autoplace_schematic_fields`, `suggest_schematic_declutter`
   - Ground truth: `run_erc(root_schematic)` + **`kicad-cli sch erc --severity-all --exit-code-violations --format json`** (**0 errors, 0 exclusions**) + `get_schematic_view` / `get_schematic_view_region` + `generate_netlist` / `export_netlist(format="KiCad")`.

### Stage 3: Schematic-to-PCB Sync & Board Rules
- Sync (Standard F8): `create_board_from_schematic(schematicPath*, boardPath)` or `sync_schematic_to_board(schematicPath, boardPath)`.
- Sync (Strict XML Netlist): `export_netlist(schematicPath*, outputPath*, format="KiCad")` $\to$ `save_board` $\to$ `sync_board_from_netlist(boardPath*, netlistPath*, mode, dryRun)` $\to$ `reload_board` $\to$ **`verify_board_against_netlist(boardPath*, netlistPath*)`** (`identical: true`).
- Board setup: `set_board_size(width*, height*, unit*)` (+ `save_board`), `add_board_outline(shape*, params*)`, `clear_board_outline`, `add_mounting_hole(position*, diameter*, padDiameter)`, `add_layer(name*, type*, position*, number)`, `set_board_origin` (wrap w/ `save_board` + `reload_board`).
- Rules & Netclasses: `set_design_rules(...)` (+ `save_board`), `create_netclass(name*, clearance, traceWidth, viaDiameter, viaDrill, diffPairWidth, diffPairGap, nets)` (+ `save_board`), `assign_net_to_class(net*, netClass*)`, `set_layer_constraints(layer*, ...)` (writes `.kicad_dru` — verify KiCad 10 syntax `hole_size`, zero `A.Layer == B.Layer`!).

### Stage 4: Placement & Clearance Verification (Gate 2)
- Initial clustering: `save_board` $\to$ `hierarchical_place(boardPath*)` $\to$ `reload_board`.
- Placement: `place_component`, `move_component`, `rotate_component`, `batch_move_components`, `align_components` (+ `save_board`), `suggest_placement(apply=false)` $\to$ verify $\to$ `suggest_placement(apply=true)` $\to$ **`save_board`**.
- Inspection & checks: `get_component_list`, `get_component_properties`, `get_component_geometry`, `get_pad_position`, `get_component_pads`, `get_pads`, `get_net_pads`, `set_footprint_type`, **`check_courtyard_overlaps(include_boundary=true)`**, **`check_placement_clearance`**, **`get_ratsnest`** (alias `estimate_airwire_lengths`).

### Stage 5: Routing, Stitching, Copper Pours & FreeRouting
- Keepouts: `save_board` $\to$ `add_rule_area(boardPath*, name*, layers*, points*, ...)` $\to$ `reload_board`; `list_rule_areas`.
- Manual critical pre-routing (FIRST, then lock): **`route_pad_to_pad`** (auto-via on layer flip), `route_trace`, `route_arc_trace`, `add_via`, `copy_routing_pattern` (+ `save_board`), `query_traces`, `modify_trace` (+ `save_board`), `delete_trace`.
- Constrained FreeRouting (remaining digital nets ONLY): `snapshot_project` $\to$ `save_board` $\to$ `check_freerouting` + `autoroute(attempts=5, targetNets=[...], timeout=300)` OR deterministic headless CLI via `gspe-python` (`pcbnew.ExportSpecctraDSN` $\to$ `freerouting --gui.enabled=false -de <in.dsn> -do <out.ses> -mp 100 -mt 4 -is sequential --router.autorouter.ignore_net_classes PLANE_GND,PLANE_PWR` $\to$ `pcbnew.ImportSpecctraSES`) $\to$ `reload_board`.
- Planes & Stitching: **`add_copper_pour(layer*, net*, clearance, outline)`** $\to$ `add_gnd_stitching_vias(dryRun=true)` $\to$ `dryRun=false` $\to$ **`save_board`** $\to$ **`refill_zones`** $\to$ **`query_zones`**.

### Stage 6: Verification, DRC & Visual QA (Gate 3)
1. `save_board` $\to$ `refill_zones` $\to$ `query_zones` $\to$ `save_board`.
2. Official KiCad 10 CLI gate: `kicad-cli pcb drc --refill-zones --save-board --all-track-errors --schematic-parity --severity-all --format json --exit-code-violations` (**0 errors, 0 unconnected, 0 parity mismatch**) $\to$ `reload_board` (if MCP stays open).
3. Cross-checks: `verify_board_against_netlist` (`identical: true`), `check_courtyard_overlaps(include_boundary=true)`, `check_placement_clearance`, `get_ratsnest` (**0 unrouted**), `get_drc_violations(severity="all")` / `check_clearance`.
4. Visual inspection: `get_board_2d_view(layers=..., responseMode="file")` + `kicad-cli pcb render --side top|bottom`.
5. Checkpoint: `snapshot_project(step="signoff", label="drc_clean")` + `save_project`.

### Stage 7: Manufacturing Export & Back-Annotation (Gate 5)
- **Gerbers:** `export_gerbers(outputDir*, layers=[...], precision=6, subtractSoldermask=true)` (or `kicad-cli pcb export gerbers --subtract-soldermask --check-zones`).
- **Drills:** `export_drill(outputDir*, format="excellon", excellonUnits="mm", drillOrigin="absolute", excellonSeparateTh=true)`.
- **Production BOM:** **`export_sch_bom(schematicPath*, outputPath*, excludeDnp=true)`** (preserves `MPN`, `LCSC`, `Manufacturer`).
- **Pick & Place (CPL):** **`export_pos(outputPath*, format="csv", units="mm", side="both", excludeDnp=true)`** (set `smdOnly=false` / omit when fab assembles THT parts to preserve `Qty FIT == CPL rows`).
- **Bare-Board E-Test Netlist:** `export_ipcd356(outputPath*)`.
- **3D / Docs / CAM:** `export_3d_cli(outputPath*, format="step"|"vrml"|"glb")`, `export_pcb_pdf`, `export_sch_pdf`, `export_ipc2581`, `export_odb`.
- **Footprint Back-Annotation:** `backannotate_footprints(boardPath*, schematicPath*, dryRun=true)` $\to$ `dryRun=false`.

---

## 6. Quick "Do This, Not That"

| ❌ NEVER Do This | ✅ ALWAYS Do This |
| :--- | :--- |
| Guess an MCP tool name (`save_schematic`, `fill_zones`, `export_cpl`, `create_backup`) | Check Section 5 above or call `search_tools` (`snapshot_project`, `refill_zones`, `export_pos`) |
| Call `add_zone`, `export_position_file`, `export_vrml`, `route_differential_pair`, `add_component_annotation`, `group_components`, or `replace_component` | Use verified replacements in Section 3 (`add_copper_pour`, `export_pos`, `export_3d_cli`, `create_netclass` + `route_trace`, etc.) |
| Pass `--refill-all-zones` to KiCad 10 `kicad-cli pcb drc` | Pass **`--refill-zones --save-board --all-track-errors --schematic-parity --severity-all --exit-code-violations`** |
| Run `freerouting --version` or deprecated `-inc` in v2.6.0 | Run `freerouting -h` to check version/flags; invoke headless with `freerouting --gui.enabled=false -de <in.dsn> -do <out.ses> -mp <passes> -mt <threads> --router.autorouter.ignore_net_classes PLANE_GND,PLANE_PWR` |
| Import `cadquery`, `OCP`, or deprecated `fitz` in `gspe-python` | Use **`build123d`** (OpenCASCADE `nanocct`) for CAD 3D and **`import pymupdf`** for PDF rendering |
| Call `export_bom` for JLCPCB/PCBA production | Call **`export_sch_bom(excludeDnp=true)`** or `kicad-cli sch export bom` |
| Run `run_drc` or `export_gerbers` with unsaved memory edits or unfilled zones | **`save_board`** $\to$ **`refill_zones`** $\to$ **`query_zones`** $\to$ **`save_board`** $\to$ **`kicad-cli pcb drc --refill-zones --save-board`** |
| Continue SWIG edits after file-based MCP tools or external `gspe-python` / FreeRouting writes | **`save_board`** $\to$ `<file-based tool / external script>` $\to$ **`reload_board`** |
