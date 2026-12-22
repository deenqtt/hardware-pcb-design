# Manufacturing Release, DFM/DFT & Documentation Standard

> Load during **Phase 5–7** (PCBA manufacturing freeze, Gerber/BOM/CPL generation, DFM/DFT audit, documentation signoff, and physical bring-up). Pair with `kicad-mcp-and-toolchain.md` for exact CLI/MCP invocations and `kicad10-presets-and-freerouting.md` for preset DRU details.

**Contents:** [1. Mandatory Documentation Catalog](#1-mandatory-documentation-catalog) | [2. PCBA Package & Atomic Sync](#2-pcba-manufacturing-package--atomic-sync) | [3. Exact CSV/JSON Schemas & 1:1 Law](#3-exact-csvjson-schemas--11-bom-cpl-law) | [4. Fab Capability Matrix & Preset Harmonization](#4-fab-capability-matrix--gspe-preset-harmonization) | [5. Assembly DFM & DFT](#5-assembly-dfm-reflow-yield--dft) | [6. Gerber/Drill/IPC Export & Phase 7 Bring-Up](#6-export-pipeline-visual-signoff--phase-7-bring-up)

---

## 1. Mandatory Documentation Catalog

Every product workspace (`<product>/`) and self-contained revision (`pcb/rev-<x>/`) must maintain machine-auditable and human-readable artifacts:

| Layer | Canonical Path / File | Format | Purpose & Rules |
|---|---|---|---|
| **AI Contract** | `AGENTS.md` | MD | Repo directory map, local CLI verification paths, naming conventions, non-negotiable QA bans |
| **Mechanical SSoT** | `MECHANICAL-CONTRACT.md` | MD | Locked `0.00 mm` PCB↔CAD datum, mounting holes, connectors, LEDs/switches, keepouts, Z-height envelope |
| **Process SOP** | `DEVELOPMENT-PLAYBOOK.md` | MD | End-to-end product development & prototype release SOP |
| **Requirements** | `docs/requirements.md` | MD | Measurable specs with unique IDs **`REQ-<CODE>-01..N`** (`REQ-SYS/PWR/IO/COMM/MECH-*`) |
| **Verification Matrix** | `docs/verification.md` | MD | Traceability table: **`REQ-*` → `AC-*` → Test Method → Evidence → Status (`PASS` / `PENDING`)** |
| **Pinout & Protocol** | `docs/pinout.md`, `pcb/rev-<x>/docs/Pinout.csv`, `docs/interface-spec.md` | MD, CSV | Connector pin maps, isolation domains, MCU pin functions, 0-based register/protocol maps |
| **Revision History** | `<product>/CHANGELOG.md` | MD | Chronological decisions per revision, review fixes, raw ERC/DRC counts, explicit `PENDING` list |
| **Navigation Index** | `README.md` (Root, Product, `pcb/`, `pcb/rev-<x>/`, `manufacturing/`, `cad/`, `rev-<x>/`) | MD | **Mandatory Status Bar in paragraph 1**, relative link table (`[BOM](BOM.csv)`), backlink (`[Back](../README.md)`) |
| **Bring-Up Checklist** | `pcb/rev-<x>/PRE-LAYOUT-AND-BRINGUP-CHECKLIST.md` | MD | ERC audit summary, locked critical BOM notes, layout priorities, Phase 7 power-on bring-up procedure |
| **Design BOM** | `pcb/rev-<x>/BOM.csv` | CSV | Locks footprint, MPN/LCSC, dielectric (C0G/X7R), voltage/temp ratings, `FIT`/`DNP`, and `BOM_Note` |
| **Machine QA Evidence** | `rev-<x>-erc.json`, `rev-<x>-drc.json`, `rev-<x>-drc-console.txt`, `verification.txt`, `manufacturing/cad/checks.json` | JSON, TXT | Raw CLI / OpenCASCADE output — never prose claims alone |
| **PCBA Fab Package** | `manufacturing/rev-<x>/BOM_JLCPCB_*.csv`, `CPL_JLCPCB_*.csv`, `SMT_Orientation_Audit_*.csv`, `Gerber_*.zip` | CSV, ZIP | Procurement, Pick-and-Place, Pin-1 rotation audit, Gerber + Excellon drill |
| **Inspection Visuals** | `schematic.pdf`, `PCB-top.pdf`, `Assembly.pdf`, `PCB-Front.png`, `PCB-Back.png`, `Multiview.png`, `Exploded.png`, `Assembly_Orientation_Preview_*.png`, `Gerber_Layers_Preview_*.png` | PDF, PNG | Fast visual engineering review without opening KiCad/CAD |
| **CAD 3D & Label** | `*.step`, `Base.stl`, `Lid.stl`, `*_Sticker_Artwork.png/.pdf` | STEP, STL, PNG, PDF | Enclosure fabrication & 1:1 label print (omit PCB `Rev` on cross-revision enclosures/stickers) |

### Documentation Honesty & Anti-Stale Rules
1. **Top Status Bar Mandatory:** Paragraph 1 of every `README.md` must declare exact state (e.g., `**STATUS: READY FOR PCB & ENCLOSURE PROTOTYPE (Final MPN, bring-up, thermal, Hi-Pot, and EMC remain PENDING).**`).
2. **Zero Stale Counts:** Never copy component counts, via counts, violation counts, or dimensions from older revisions. Re-read the latest `erc.json`, `drc.json`, `BOM.csv`, `CPL.csv`, and `checks.json` before updating `README.md` or `CHANGELOG.md`.
3. **Strict QA Honesty:** Passing `0` ERC, `0` DRC, `2.4/6.4/8.0 mm` DRU rules, and `100%` B-Rep `0.0 mm³` interference proves **CAD prototype readiness only** — never physical/lab/certification pass. All lab items stay **`PENDING`** until physical measurements are attached.

---

## 2. PCBA Manufacturing Package & Atomic Sync

Maintain strict separation between canonical source (`pcb/rev-<x>/*.kicad_*`), review outputs (`pcb/rev-<x>/out/`), and fabrication freeze (`manufacturing/rev-<x>/`), synchronized atomically:

1. **Zones Filled First:** After the final trace, via, silkscreen, or keepout edit, always run `kicad-cli pcb drc --refill-zones --save-board ...` (or MCP `save_board -> refill_zones -> query_zones -> save_board`) so `*.kicad_pcb` is saved with **filled zones** and `0` errors / `0` unconnected / `0` schematic parity mismatch / `0` silkscreen warnings.
2. **Single-Pipeline Simultaneous Overwrite:** One unified export/verify script must overwrite all of the following from the **exact same `*.kicad_pcb` commit**:
   - `pcb/rev-<x>/out/gerber/*` and `pcb/rev-<x>/out/<PROJECT>-Gerber-REVIEW.zip`
   - `pcb/rev-<x>/out/PCB-Front.png`, `PCB-Back.png`, `PCB-top.pdf`, `Assembly.pdf`
   - `pcb/rev-<x>/rev-<x>-drc.json` and `rev-<x>-drc-console.txt`
   - `manufacturing/rev-<x>/Gerber_*.zip`, `BOM_JLCPCB_*.csv`, `CPL_JLCPCB_*.csv`, `SMT_Orientation_Audit_*.csv`, `Assembly_Orientation_Preview_*.png`, `Gerber_Layers_Preview_*.png`
3. **Stackup & Fab Notes (`manufacturing/rev-<x>/README.md`):** Explicitly record target fab, layer count, board thickness, copper weight (`1 oz` / `2 oz`), exact impedance stackup ID (`JLC04161H-7628` or `JLC04161H-3313`), finish (`ENIG` / `HASL`), solder mask color, internal milled slots (`2.0 mm` AC / `3.0 mm` HV), and 3D DFM viewer verification checklist.
4. **Clean Git Tree:** Never commit transient or scratch artifacts (`*.dsn`, `*.ses`, `*.rules`, `freerouting.log`, `*.bak`, `*-backups/`, `*.lck`, `fp-info-cache`, `*.kicad_prl`, `tmp-*`, `rebuild-*`).

---

## 3. Exact CSV/JSON Schemas & 1:1 BOM-CPL Law

### A. Design BOM (`pcb/rev-<x>/BOM.csv`)
Locked at Phase 1 (schematic signoff) to preserve engineering constraints (include `MPN`/`LCSC` columns or encode in `BOM_Note`):
```csv
"Refs","Value","Footprint","Qty","DNP","BOM_Note"
"C1","4.7uF 100V X7R","Capacitor_SMD:C_1206_3216Metric","1","","Hot loop: place directly at U1 VIN/PGND pins"
"C112 C122","100n 50V C0G","Capacitor_SMD:C_1206_3216Metric","2","","Mandatory C0G/NP0 50V; DO NOT substitute X7R"
"R114","0R","R_0402_1005Metric","1","DNP","Leave DNP during initial SWD firmware bring-up"
```

### B. Fab PCBA BOM (`manufacturing/rev-<x>/BOM_JLCPCB_*.csv`)
Upload-ready 4-column JLCPCB format (prefer JLCPCB Basic parts `$0` fee over Extended `$3` fee; verify stock `>1k`–`>10k`):
```csv
Comment,Designator,Footprint,LCSC Part #
100nF,"C12, C18, C22",C_0603_1608Metric,C14663
```

### C. Pick-and-Place CPL (`manufacturing/rev-<x>/CPL_JLCPCB_*.csv`)
Bottom-left board origin (JLCPCB convention), units in `mm`, `Top`/`Bottom` layer names, rotation corrected for JLCPCB tape-and-reel Pin-1:
```csv
Designator,Mid X,Mid Y,Layer,Rotation
C1,74.000mm,49.400mm,Top,180.0
U3,42.500mm,58.000mm,Top,270.0
```

### D. Strict 1:1 BOM–CPL Consistency Law
- **`Sum(Qty of FIT parts in BOM_JLCPCB) == Exact data row count in CPL_JLCPCB`**.
- **MUST EXCLUDE** from both PCBA BOM and CPL: mechanical non-assembly parts (`H1..Hn` mounting holes, global/local fiducials, copper net-ties `NT1`, test-point-only bare pads) and `DNP` components.
- **THT Assembly Rule:** If the fab populates through-hole parts (JLCPCB Extended/THT PCBA), **include those THT designators in both BOM and CPL** (do not blindly pass `smdOnly=true` when THT parts are ordered assembled).

### E. Pin-1 & Polarity Audit (`SMT_Orientation_Audit_*.csv` — 14 Exact Columns)
Mandatory to prevent #1 PCBA defect (90°/180°/270° KiCad IPC-7351 vs LCSC reel rotation mismatch on diodes, QFN/QFP ICs, SOT-23, electrolytics, USB-C):
```csv
Designator,Value,LCSC,Footprint,Mount,Mid_X_mm,Mid_Y_mm,KiCad_Rot_deg,JLC_Offset_deg,CPL_Rot_deg,Pin1_Board_Quadrant,Pin1_Net,Pin2_Net,Verification_Note
D1,SS510,C181068,D_SMC,SMT,74.90,41.00,0.0,180.0,180.0,Mid-Left,VIN_PROT,VIN_CMC_P,"Pin1=Cathode K on KiCad Left -> JLCPCB +180 deg; verify band in 3D viewer"
```
Always generate **`Assembly_Orientation_Preview_*.png`** (Pin-1 dot and cathode markers plotted over `F.Cu`) and **`Gerber_Layers_Preview_*.png`**.

### F. Pinout Table (`pcb/rev-<x>/docs/Pinout.csv`)
```csv
Connector,Pin,Signal,Domain,Notes
J1,1,ETH_TD+,Logic (ETH_DIFF_100R),100 Ohm diff pair via ESD array
```

---

## 4. Fab Capability Matrix & GSPE Preset Harmonization

Stay inside **Safe Engineering Rule** to avoid surcharges and yield loss across JLCPCB and PCBWay:

| Feature | JLCPCB No-Surcharge | JLCPCB Absolute Min | PCBWay No-Surcharge | Safe Engineering Rule |
|---|---|---|---|---|
| **Trace / Space (2L, 1 oz)** | **5 / 5 mil** (0.127 mm) | 4 / 4 mil (0.10 mm) | **6 / 6 mil** (0.15 mm) | **`≥ 6 / 6 mil` (0.15 mm)** |
| **Trace / Space (4L+, 1 oz)** | **4 / 4 mil** (0.10 mm)* | 3.0 / 3.0 mil (+20% fee) | **5–6 / 5–6 mil** | **`≥ 5 / 5 mil` (0.127 mm)** (4 mil only for fine BGA/QFN) |
| **Trace / Space (2 oz Cu)** | **8 / 8 mil** (0.20 mm) | 6 / 6 mil | **8 / 8 mil** (0.20 mm) | **`≥ 8 / 8 mil` (0.20 mm)** |
| **Min Via Drill / Pad** | **0.30 / 0.45–0.50 mm** (2L free); **0.20–0.30 mm** (4L+ free) | 0.15 / 0.25–0.30 mm (fee) | **0.30 / 0.60 mm** | **0.30 / 0.60 mm** (2L); **0.25 / 0.50 mm** or **0.20 / 0.45 mm** (4L+) |
| **Min Annular Ring** | **0.13–0.15 mm** (5–6 mil) | 0.075–0.10 mm | **0.15 mm** (6 mil) | **`≥ 0.15 mm`** (pad `≥ drill + 0.30 mm`) |
| **Min NPTH Drill** | **0.50 mm** | 0.50 mm | **0.50 mm** | `≥ 0.50 mm` (M2 = 2.2, M2.5 = 2.7, M3 = 3.2 mm) |
| **Solder Mask Dam (Bridge)** | **0.10 mm** green (**0.13 mm** black/white/matte) | 0.08 mm | **0.10 mm** (4 mil) | **`≥ 0.10 mm`** (`≥ 0.13 mm` black/white/matte) |
| **Solder Mask Expansion** | 0.05 mm (2 mil) / side | 0.038 mm | 0.05 mm | Leave **`0.00 mm`** in KiCad (fab applies process swell) |
| **Silkscreen Width / Height** | **0.15 mm / 1.0 mm** | 0.10 mm / 0.8 mm | **0.15 mm / 0.8 mm** | **`≥ 0.15 mm` stroke, `≥ 1.0 mm` height; ZERO pad overlap** |
| **Copper-to-Board Edge** | **0.30 mm** routed / **0.40–0.50 mm** V-cut | 0.20 mm | **0.30 mm** | **`≥ 0.50 mm`** (`≥ 1.0 mm` AC / `≥ 1.5 mm` HV) |
| **Via-in-Pad (VIPPO)** | **Free on 6L+** (low cost epoxy-filled 4L) | Paid surcharge on 2L | Paid advanced option | Avoid on 2L; specify **Epoxy Filled & Capped** on 4L+ |

*\*3.5 mil is supported on JLCPCB 4L+, but 3.0–3.5 mil can trigger a +20% difficulty surcharge depending on tier — stay `≥ 4–5 mil`.*

### Mandatory Harmonization with GSPE KiCad 10 Presets (`01`–`06`)
1. **2-Layer vs 4-Layer Via Surcharge Trap:** GSPE Presets `01`–`05` allow `0.45/0.25 mm` (`0.10 mm` annular) or `0.50/0.25 mm` (`0.125 mm` annular) or `0.45/0.20 mm` (Preset 05 RF). On **JLCPCB 2-layer boards** (e.g., Preset 01 used in 2L mode), free-tier minimum via drill is **`0.30 mm`** (`0.60/0.30 mm` pad/drill) — override via size to `0.60/0.30 mm` on 2L to avoid paid drill surcharges. Preset 06 (`2 oz` Cu) already enforces `0.60/0.30 mm` (`0.15 mm` annular).
2. **Edge Clearance & Depaneling Mode:** Preset 05 RF sets `edge_clearance = 0.35 mm`, which is **routed / tab-route (mouse-bite) ONLY** — never panelize Preset 05 with V-cut (V-cut requires `≥ 0.40–0.50 mm`). Presets `01`–`03` (`0.40 mm`), `04` (`0.50 mm` SELV / `1.00 mm` AC), and `06` (`0.60 mm` Logic / `1.50 mm` HV) are V-cut safe for SELV zones when `≥ 0.40–0.50 mm`.
3. **Silkscreen Floor vs Legibility Target:** Presets `01`–`05` set DRC minimums to `0.12–0.14 mm` stroke / `0.75–0.80 mm` height (only Preset 06 sets `0.15 / 1.00 mm`). Treat preset values as the **DRC floor** and target **`≥ 0.15 mm` stroke / `≥ 0.80–1.00 mm` height** wherever board space permits so text does not wash out at fab.
4. **Preset BOM Fields Note:** The stock `.kicad_pro` preset files currently use default KiCad `bom_settings.fields_ordered` (without `MPN`/`LCSC` columns pre-added) — always inject/verify `MPN`, `LCSC`, and `BOM_Note` via schematic symbol fields and the BOM generation script.

---

## 5. Assembly DFM, Reflow Yield & DFT

### Assembly DFM Rules
1. **Anti-Tombstoning (0402 / 0603 Passives):** Enforce symmetric thermal mass on both pads. Never tie one pad directly to a wide plane while the other connects to a thin `0.15 mm` trace. Use symmetric **`0.15–0.25 mm` neck-downs** or **4-spoke thermal reliefs**.
2. **Zero Acid Traps:** Eliminate acute trace angles (`< 90°`) at pad entries and T-junctions; use `90°` or `135°` (`45°` miter) entries.
3. **Via-in-Pad Control:** Never drop an open, unplugged via inside an SMD pad (solder wicks down the barrel causing open joints). Fan out with a short dogbone leaving **`≥ 0.15 mm` solder mask web** between pad and via, OR explicitly order **VIPPO (Epoxy Filled & Capped)** on 4L+.
4. **Fiducial Marks (SMT Vision Alignment):**
   - **Global:** Place **3 asymmetric global fiducials** near board corners (`≥ 5.0 mm` from board edge) on every SMT side. Geometry: **`1.0 mm` bare copper circle** + **`2.0 mm` solder mask opening** (zero copper/silkscreen inside opening).
   - **Local:** Add **2 diagonal local fiducials** around every fine-pitch (`≤ 0.5 mm`) QFN, LQFP, or BGA package.
5. **Courtyard & Tall-Part Clearance:** Enforce **zero courtyard/OBB overlaps**. Keep tall components (electrolytics, inductors, connectors) **`≥ 1.5–2.0 mm`** from fine-pitch ICs for AOI line-of-sight and hot-air rework clearance.
6. **Post-Assembly Polarity Silkscreen:** Every polarized part must have an unambiguous marker **visible AFTER assembly (outside body/courtyard)**: Pin-1 dot/triangle/chamfer on ICs & connectors, Cathode (`K`) bar on diodes/LEDs, `+` on electrolytics/tantalums. Always enable **`subtractSoldermask: true`** so zero ink lands on exposed pads.

### Design for Testability (DFT)
1. **Test Points:** Place **`1.0 mm` bare SMD circular pads** (or `1.0 mm` PTH loops) on every power rail (`+24V`, `+5V`, `+3V3`, `+1V8`, `AVDD`, isolated rails), multiple **adjacent GND pads** near switching/high-speed nodes (for short oscilloscope ground-spring probing), `NRST`, `BOOT0`/straps, `PG`, and all buses (`SWD`, `UART`, `I2C`, `SPI`, `RS-485`, `CAN`). For single-side bottom ICT, keep pitch **`≥ 1.27 mm`** (ideal `≥ 2.54 mm`) and `≥ 2.0 mm` from tall parts.
2. **Debug Headers:** Include a keyed **SWD/JTAG** header (10-pin `1.27 mm` Cortex Debug or Tag-Connect `TC2030` with `VTREF` + `GND`) AND a 3-pin **UART (`TX`/`RX`/`GND`)** debug header.
3. **Power-Rail Isolation Shunts:** Insert **`0 Ω` jumpers** (`0603`/`0805`) or 2-pin `2.54 mm` shunt headers between regulator outputs and major load domains (MCU, radio, analog, isolated DC-DC) for independent bring-up and active/sleep current measurement.

---

## 6. Export Pipeline, Visual Signoff & Phase 7 Bring-Up

### A. Mandatory Pre-Fab Export Checklist
- [ ] **Schematic-to-PCB Parity & DRC = 0:** `kicad-cli pcb drc --refill-zones --save-board --all-track-errors --schematic-parity --severity-all --format json --exit-code-violations` passes (`0` errors, `0` unconnected, `0` parity mismatch, `0` silkscreen warnings).
- [ ] **Gerber RS-274X / X2 Layers:** `F.Cu`, `B.Cu`, `In1.Cu`..`InN.Cu` (stackup order matches fab), `F.Mask`, `B.Mask`, `F.Paste`, `B.Paste`, `F.SilkS`, `B.SilkS` (`--subtract-soldermask` / `subtractSoldermask: true`), and closed `Edge.Cuts` including all internal milled isolation slots (`2.0 mm` AC / `3.0 mm` HV).
- [ ] **Excellon Drill Files:** Format `excellon`, units `mm` (`--excellon-units mm`), drill origin matching Gerber (`--drill-origin absolute` for default Gerber, or `--drill-origin plot` when Gerber uses `--use-drill-file-origin`), **separate PTH and NPTH `.drl` files** (`--excellon-separate-th` / `excellonSeparateTh: true`). Zip Gerbers + Drills together.
- [ ] **Bare-Board E-Test Netlist:** Export **IPC-D-356** (`kicad-cli pcb export ipcd356` / MCP `export_ipcd356`) for flying-probe QA on 4L+ and commercial builds.
- [ ] **BOM & CPL Generation:** Use `kicad-cli sch export bom` / MCP **`export_sch_bom(excludeDnp=true)`** (NEVER broken/raw `export_bom`) and `kicad-cli pcb export pos` / MCP **`export_pos`** (NEVER broken `export_position_file`), then apply fab rotation offsets to produce `BOM_JLCPCB_*.csv`, `CPL_JLCPCB_*.csv`, and `SMT_Orientation_Audit_*.csv`. Verify `Qty FIT == CPL rows`.
- [ ] **Independent Visual Signoff:**
  1. Open the final zipped Gerbers + Drills in **`gerbv`** (or KiCad GerbView): verify board outline, milled slots, inner plane isolation moats, solder mask dams, drill alignment, and zero silkscreen on pads.
  2. Upload Gerbers + BOM + CPL to **JLCPCB 3D SMT Placement Preview** and visually verify **every IC, diode, LED, electrolytic capacitor, and connector Pin-1 orientation** before ordering.

### B. Phase 7 Physical Bring-Up & Lab Signoff (`PENDING` Until Measured)
Document in `pcb/rev-<x>/PRE-LAYOUT-AND-BRINGUP-CHECKLIST.md` and track in `docs/verification.md`:
1. **Incoming Inspection:** Check bare/assembled PCBA against `Assembly_Orientation_Preview_*.png`, solder joints, and milled slot dimensions.
2. **Cold Continuity Check:** Verify zero dead shorts (`Ω` check) across every power rail (`VIN`, `+5V`, `+3V3`, isolated rails) to GND/PE before applying power.
3. **Current-Limited Smoke Test:** Power via bench PSU with conservative current limit (e.g., `100–200 mA`), isolation shunts open; verify quiescent draw and zero hot spots.
4. **Rail Verification (No-Load & Full-Load):** Measure DC accuracy, ripple (ground-spring probe), UVLO threshold, and isolated DC-DC rail regulation (with mandatory preload).
5. **Progressive DNP & Firmware Bring-Up:** Flash via SWD with WDI `0 Ω` DNP open; confirm MCU boot, clock, comms (Ethernet/RS-485/CAN/USB/RF), then populate WDI jumper and verify watchdog reset behavior.
6. **Mechanical & Environmental Qualification:** Verify 3D-printed/molded enclosure drop-in fit (`0.0 mm` interference), LED light-pipe alignment, thermal soak under max load, **Hi-Pot / dielectric withstand** (`1.5 / 2.5 / 3.0–4.0 kVrms` per product class), and **EMC/Surge IEC 61000-4-x**.
7. **Status Transition Rule:** Only after measured lab reports are archived in the repo may any `PENDING` entry in `docs/verification.md` be updated to **`PASS`**.
