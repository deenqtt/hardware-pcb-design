# Repository Architecture, 7-Phase Hardware Workflow & QA Policy

**Contents:** [1. Repository & Foldering Architecture](#1-repository--foldering-architecture) | [2. Git, Branching & Artifact Sync](#2-git-branching--artifact-sync) | [3. 7-Phase Hardware Pipeline & Hard Gates](#3-7-phase-hardware-pipeline--hard-gates) | [4. Requirements Contract & 5 Templates](#4-requirements-contract--5-templates) | [5. Anti-Boilerplate-Leak Checklist](#5-anti-boilerplate-leak-checklist-pcb_requirement) | [6. QA Honesty & Anti-Stale Policy](#6-qa-honesty--anti-stale-policy) | [7. Repo & Workflow DO / DON'T](#7-repo--workflow-do--dont)

---

## 1. Repository & Foldering Architecture

### Core Structural Pillars
1. **Strict Separation of Platform Standard (Root) vs. Product Workspace (`<product-code>/`):**
   - Root holds cross-product contracts: `.gitignore`, `AGENTS.md`, `README.md`, `MECHANICAL-CONTRACT.md` (SSoT PCB↔CAD), `DEVELOPMENT-PLAYBOOK.md`, and `docs/product-requirements/` (`REQ-COM-*`, `REQ-<SKU>-*`).
   - Each product lives in its own top-level **lowercase** folder (`<product-code>/`).
2. **4 Separated Domains Inside Every Product:**
   - `pcb/` — Electrical design per isolated revision (`rev-a/`, `rev-b/`, ...).
   - `manufacturing/` — Vendor-ready packages split into `cad/` (3D enclosure + 1:1 sticker) and `rev-<x>/` (PCBA fab bundle).
   - `docs/` — Engineering contracts, architecture, pinout, register/protocol spec, traceability matrix (`verification.md`), logos, renders, and presentation assets.
   - `firmware/` — Embedded source/tests or firmware interface contract (isolated from CAD files).
3. **Full Self-Contained Revision Isolation (`pcb/rev-<x>/`):**
   - Previous revisions are immutable history; never overwrite or mix revisions in one folder.
   - Every `pcb/rev-<x>/` carries its own local symbol library (`*.kicad_sym`), footprint library (`*.pretty/`), local 3D models (`3dmodels/`), and `fp-lib-table` / `sym-lib-table` using **`${KIPRJMOD}`** (zero absolute paths) so any machine or AI agent can open and build it cleanly.
4. **Single Canonical Location (Source of Truth vs. Review Output vs. Fab Freeze):**
   - *Source of truth:* `*.kicad_sch`, `*.kicad_pcb` (saved with zones filled), `*.kicad_pro`, `*.kicad_dru`, `case.py`, `sticker.py`.
   - *Fast review outputs:* `pcb/rev-<x>/out/`.
   - *Fabrication freeze:* `manufacturing/rev-<x>/` and `manufacturing/cad/`.

### Canonical Lowercase Folder Blueprint
All primary directory names **MUST be lowercase** (`pcb/`, `manufacturing/`, `docs/`, `firmware/`, `out/`, `gerber/`, `cad/`, `scripts/`, `3dmodels/`).

```text
<product-repo>/
├── .gitignore                          # See mandatory ignore list in §2
├── AGENTS.md                           # AI execution contract, local toolchain, hard QA gates
├── README.md                           # Product index, revision status, relative links
├── MECHANICAL-CONTRACT.md              # SSoT: PCB dims, datum, mounting holes, I/O, LED/UI, Z-limits
├── DEVELOPMENT-PLAYBOOK.md             # End-to-end engineering playbook & DoD
├── docs/product-requirements/          # Product-line specs (REQ-COM-* & REQ-<SKU>-*)
│
└── <product-code>/                     # Lowercase (e.g., gspe-6317, smart-meter-v1)
    ├── README.md                       # Status bar (para 1), architecture summary, link index
    ├── CHANGELOG.md                    # Structured per-revision changes (sch, PCB, CAD, audits)
    ├── pcb/
    │   ├── README.md                   # Revision history table (rev-a .. rev-x)
    │   └── rev-<x>/                    # Self-contained revision directory
    │       ├── README.md               # Build notes, raw ERC/DRC results, QA status
    │       ├── <PROJECT>.kicad_pro     # KiCad 10 project (preset ERC/DRC/Netclass/stackup)
    │       ├── <PROJECT>.kicad_sch     # Root hierarchical schematic (index blocks only)
    │       ├── 01_power.kicad_sch      # Lowercase domain child sheets (01..06)
    │       ├── <PROJECT>.kicad_pcb     # PCB layout (zones MUST be saved filled)
    │       ├── <PROJECT>.kicad_dru     # KiCad 10 custom design rules
    │       ├── <LIB>.kicad_sym / <LIB>.pretty/ / 3dmodels/
    │       ├── fp-lib-table            # MUST use ${KIPRJMOD}/...
    │       ├── sym-lib-table           # MUST use ${KIPRJMOD}/...
    │       ├── BOM.csv                 # Design BOM (FIT/DNP, ratings, MPN/LCSC, BOM_Note)
    │       ├── schematic.pdf           # Full visual review export
    │       ├── PRE-LAYOUT-AND-BRINGUP-CHECKLIST.md # Optional ERC/footprint lock & bring-up plan
    │       ├── rev-<x>-drc.json        # KiCad 10 DRC JSON (machine-readable)
    │       ├── rev-<x>-drc-console.txt # KiCad 10 DRC text (human-readable)
    │       ├── scripts/                # Optional verified build/audit scripts
    │       ├── docs/                   # Pinout.csv, Mekanik.md, Perakitan.md, Dimensi.svg
    │       └── out/                    # Review outputs from latest *.kicad_pcb
    │           ├── rev-<x>-erc.json    # Must be 0 violations, 0 exclusions
    │           ├── <PROJECT>.net       # KiCad CLI netlist for parity/pinout audit
    │           ├── PCB-Front.png / PCB-Back.png / PCB-top.pdf / Assembly.pdf
    │           ├── <PROJECT>-Gerber-REVIEW.zip
    │           ├── verification.txt    # Automated audit PASS/FAIL summary
    │           └── gerber/             # Loose Gerber + Excellon (100% synced with ZIP)
    ├── manufacturing/
    │   ├── README.md                   # Index of CAD & per-revision PCBA packages
    │   ├── cad/                        # case.py, sticker.py, STEP, STL, Multiview/Exploded PNG,
    │   │                               # Sticker PNG/PDF 1:1, checks.json (see cad-enclosure-and-sticker.md)
    │   └── rev-<x>/                    # Gerber ZIP, BOM_<FAB>, CPL_<FAB>, SMT_Orientation_Audit,
    │                                   # preview PNGs/PDF, fab README (see manufacturing-dfm-dft-docs.md)
    ├── docs/                           # requirements.md, architecture.md, pinout.md,
    │                                   # interface-spec.md, verification.md, logos & renders
    └── firmware/                       # README.md, src/, tests/
```

---

## 2. Git, Branching & Artifact Sync

- **Branching Rule (`1 Product / 1 Revision = 1 Branch`):** Use `feat/<product>-rev-<x>` or `fix/<product>-rev-<x>-<topic>`. Never mix multiple products in a single PR.
- **Mandatory `.gitignore` Entries:**
  - KiCad & Python backups/cache: `*.bak`, `*-backups/`, `*.lck`, `fp-info-cache`, `*.kicad_prl`, `__pycache__/`
  - AI scratch & temporary rebuilds: `tmp-*`, `tmp-*.mjs`, `rebuild-*`, `*.diff`
  - FreeRouting transients: `*.dsn`, `*.ses`, `*.rules`, `freerouting.log`
- **Atomic Artifact Synchronization:** One unified export/sync pipeline must overwrite `out/gerber/*`, `*-Gerber-REVIEW.zip`, `manufacturing/rev-<x>/*`, `rev-<x>-drc.json`, and `rev-<x>-drc-console.txt` from the **exact same `*.kicad_pcb` commit** before PR merge.
- **Secrets & Path Hygiene:** Zero API keys, credentials, or personal absolute paths anywhere in scripts, tables, or project files.

---

## 3. 7-Phase Hardware Pipeline & Hard Gates

**Execution Discipline:** Never skip phases. Run **1 phase = 1 objective CLI gate**. Start every session by reading `AGENTS.md`, `MECHANICAL-CONTRACT.md`, and `docs/requirements.md` before writing any file. Always report raw CLI numbers (`erc.json`, `drc.json`, `checks.json`, BOM vs. CPL counts) plus visual inspection of rendered PDFs/PNGs.

| Phase | Core Activities & Deliverables | Hard Quality Gate / Exact CLI (`rc=0`) & Stop Points | Deep Reference |
| :--- | :--- | :--- | :--- |
| **Phase 0** Bootstrap & Contract Lock | Gather product profile; **ask technical clarifying questions first** to remove assumptions. Create lowercase repo tree, `AGENTS.md`, `docs/requirements.md` (`REQ-*`), `MECHANICAL-CONTRACT.md`, `docs/verification.md` (all `PENDING`), `README.md`, `.gitignore`. | **STOP — HUMAN APPROVAL GATE 0:** Halt and obtain explicit human sign-off on `docs/requirements.md` and `MECHANICAL-CONTRACT.md` before entering Phase 1. | This file + [cad-enclosure-and-sticker.md](cad-enclosure-and-sticker.md) |
| **Phase 1** Hierarchical Schematic & BOM Lock | Copy matching KiCad 10 preset (`01`–`06`). Build numbered, left-to-right **Real-Wired** multi-sheet schematic (`01_power`..`06_io`) with local `${KIPRJMOD}` libs, Principal Engineer review, locked `pcb/rev-<x>/BOM.csv` (`BOM_Note`), and `PRE-LAYOUT-AND-BRINGUP-CHECKLIST.md`. | **GATE 1:** `kicad-cli sch erc --severity-all --exit-code-violations --format json -o out/rev-<x>-erc.json <PROJECT>.kicad_sch` → **`0` violations, `0` exclusions**; `kicad-cli sch export netlist` → **`0` single-node connected nets**; `junctions > 0`; **`wires / (local_labels + global_labels) >= 1.8`**; `schematic.pdf` **`0` overlapping text**. | [schematic-and-components.md](schematic-and-components.md) |
| **Phase 2** PCB Setup & Placement | Sync `<PROJECT>.kicad_pro` + `<PROJECT>.kicad_dru`, draw `Edge.Cuts`, lock mounting holes/connectors/LEDs/switches (`(locked yes)`), import netlist (`100%` parity), block-place (TVS at connector edge, tight SMPS hot-loop, thermal/analog isolation), save placed snapshot. | **GATE 2:** **`0.00 mm`** mechanical parity vs. `MECHANICAL-CONTRACT.md`; **`0` OBB/courtyard overlaps**; **`0` edge/bolt/light-pipe keepout violations**; all component heights within `Z` envelope. | [pcb-stackup-routing-si-pi.md](pcb-stackup-routing-si-pi.md) |
| **Phase 3** Routing, Planes & Custom DRU | Add 4-layer isolation/RF/magnetics Rule Areas & solid planes (`In1.Cu` GND, `In2.Cu` PWR). **Pre-route & lock** critical nets manually → FreeRouting `.dsn`/`.ses` (`F.Cu`/`B.Cu` only, `+0.02 mm` DSN guard) → post-routing hygiene (`45°`, 0 acid traps/stubs, `Remove islands: Always`, `connect_pads no` on `F.Cu` aux GND, via stitching, `F.SilkS` vector logo + rev). **Save zones filled.** | **GATE 3:** `.kicad_dru` compiles with **`0` errors** (`hole_size`, no `A.Layer == B.Layer`); `kicad-cli pcb drc --refill-zones --save-board --all-track-errors --schematic-parity --severity-all --exit-code-violations --format json -o rev-<x>-drc.json <PROJECT>.kicad_pcb` → **`0` errors, `0` unconnected, `0` parity mismatch, `0` silkscreen warnings**. | [pcb-stackup-routing-si-pi.md](pcb-stackup-routing-si-pi.md) + [kicad10-presets-and-freerouting.md](kicad10-presets-and-freerouting.md) |
| **Phase 4** Parametric 3D Enclosure & 1:1 Sticker | Author `manufacturing/cad/case.py` (`Build123d` via `gspe-python`) consuming exact PCB datum (`0.00 mm`) to generate `*.step`, `Base.stl`/`Lid.stl`, `Multiview.png`, `Exploded.png`, `checks.json`. Author `sticker.py` for 1:1 PNG + PDF/DXF (no PCB Rev on case/sticker). | **GATE 4:** `checks.json` = **`100%` B-Rep valid**, **`0.0 mm³` interference** across all part pairs, passes drop/lift assembly sweep, watertight STLs, visual match of `0°`/`180°` connector pinout labels. | [cad-enclosure-and-sticker.md](cad-enclosure-and-sticker.md) |
| **Phase 5** PCBA Fab Package & Orientation Audit | Run unified export overwriting `out/gerber/*`, `*-Gerber-REVIEW.zip`, renders/PDFs, and `manufacturing/rev-<x>/*`: Gerber ZIP, `BOM_<FAB>`, `CPL_<FAB>`, `SMT_Orientation_Audit_*.csv`, orientation & Gerber preview PNGs, fab `README.md`. | **GATE 5:** **`Total Qty FIT == CPL row count` (1:1)**; loose `out/gerber/*` 100% synced with ZIP & `manufacturing/rev-<x>/*`; `SMT_Orientation_Audit` verified; ready for vendor 3D DFM viewer. | [manufacturing-dfm-dft-docs.md](manufacturing-dfm-dft-docs.md) |
| **Phase 6** Docs Sync, Review & PR Merge | Update root/product/revision/manufacturing `README.md`, `CHANGELOG.md`, `docs/verification.md` from latest build artifacts. Open PR on dedicated `feat/<product>-rev-<x>` branch. | **GATE 6 (Pre-Fab DoD):** Clean `git status` with zero `*.dsn`, `*.ses`, `*.rules`, `freerouting.log`, `tmp-*`, or `rebuild-*`; all README numbers match latest JSON/CSV outputs. | [manufacturing-dfm-dft-docs.md](manufacturing-dfm-dft-docs.md) |
| **Phase 7** Physical Prototype & Lab Bring-Up | Human + Lab executes `PRE-LAYOUT-AND-BRINGUP-CHECKLIST.md`: vendor 3D viewer check, current-limited smoke test, unloaded/loaded rail measurements, staged DNP population, 3D-printed enclosure fit, thermal, hi-pot, EMC/surge. | **FINAL DoD:** Transition items in `docs/verification.md` from **`PENDING` → `PASS`** *only* after measured lab evidence is attached. | [manufacturing-dfm-dft-docs.md](manufacturing-dfm-dft-docs.md) |

---

## 4. Requirements Contract & 5 Templates

### Numbered Traceability Contract (`REQ-*` → `AC-*` → `docs/verification.md`)
Every product specification (`docs/requirements.md`) uses numbered IDs across 5 domains (plus optional platform-wide `REQ-COM-*` / `REQ-<SKU>-*`), mapped 1:1 to acceptance criteria (`AC-*`) in `docs/verification.md`:
- **`REQ-PWR-*`** — Nominal/range input voltage, max power (`PENDING` full-load/idle test), input protection order & `Vc < Vin_max` margin.
- **`REQ-SYS-*`** — MCU/SoC, memory, debug interface (`SWD/JTAG/UART`), watchdog & **Fail-Safe Default** (all outputs/actuators OFF/safe during reset, boot, or comms loss).
- **`REQ-IO-*`** — Channel count, signal range, resolution/accuracy, galvanic isolation (`VDC` rating, same-layer clearance locked in `.kicad_dru` + 4-layer keepout, hi-pot `PENDING`).
- **`REQ-COMM-*`** — Protocol/PHY/ESD/impedance, LEDs/switches/display locked to `0.00 mm` parity with `MECHANICAL-CONTRACT.md`.
- **`REQ-MECH-*`** — PCB outline, mounting holes, connectors, Z-height envelope (`0` OBB overlap, `checks.json` `100%` B-Rep & `0.0 mm³`), KiCad 10 CAD quality (`0` ERC, `0` DRC, `0` unconnected, `0` parity mismatch, `BOM = CPL` 1:1).

### 5 Reusable Contract Templates (`~/Documents/pcb-requirement/templates/`)

| Template File | Target Location in Product Repo | Purpose |
| :--- | :--- | :--- |
| `AGENTS.template.md` | `<repo>/AGENTS.md` | Locks SSoT links, 5 directories, local CLI commands, 6 non-negotiable engineering rules, and QA Honesty Policy. |
| `PRODUCT-REQUIREMENTS.template.md` | `<product>/docs/requirements.md` | Defines numbered `REQ-PWR/SYS/IO/COMM/MECH-*` and `AC-*` contract feeding `docs/verification.md`. |
| `MECHANICAL-CONTRACT.template.md` | `<repo>/MECHANICAL-CONTRACT.md` | Locks PCB dims, `kicad_to_cad` datum, bolt bosses, edge connectors, LEDs/switches, keepouts, and Z-stackup. |
| `CUSTOM-RULES.template.kicad_dru` | `<product>/pcb/rev-<x>/<PROJECT>.kicad_dru` | KiCad 10 DRU baseline (`(version 1)`, `hole_size`, no `A.Layer == B.Layer`); for full presets `01`–`06` see [kicad10-presets-and-freerouting.md](kicad10-presets-and-freerouting.md). |
| `CHECKLIST-QA.template.md` | `<product>/pcb/rev-<x>/CHECKLIST-QA.md` | Gate 1–5 binary DoD sign-off checklist from ERC/Real-Wired through CAD `checks.json` and PCBA sync. |

---

## 5. Anti-Boilerplate-Leak Checklist (`pcb_requirement/`)

When onboarding any of the **147 product folders** under `~/Documents/pcb-requirement/pcb_requirement/`, real audits revealed template-generator boilerplate leaking into product `PANDUAN-SCHEMATIC.md` and `PANDUAN-PCB-LAYOUT.md` files. Run all 6 filters during **Phase 0/1**:

1. **Treat `GSPE-REQUIREMENT.md` + Product PDF Datasheet as Primary Truth:** Never copy blocks from `PANDUAN-SCHEMATIC.md` or `PANDUAN-PCB-LAYOUT.md` unless the feature is confirmed in `GSPE-REQUIREMENT.md` and the datasheet.
2. **Strip Non-Applicable Catalog Sub-Blocks:** Remove shared catalog boilerplate irrelevant to the target SKU *(real leaks caught: `dx2-t1` temperature-only sensor containing GbE, water-leak, relay, and 1U asset-strip blocks; `nbes0304` dry-contact sensor containing CAN, GbE/PoE+, Zigbee, smoke, and RFID blocks)*.
3. **Reconcile Internal §2 BOM vs. §3 Sheet Prose vs. §5 Layout Contradictions:** Verify every IC, power rail, and connector matches across all sections *(real leak caught: `slink-lz07wf` Wi-Fi+BLE gateway listed `TPS54360BDDA` in §2 vs. `LM5145/LM5164` in §3, attached a 4G `+3.8V` cap bank note to `ESP32-S3`, and placed `U_RF1 + J_SIM` in layout despite having no cellular modem or SIM slot)*.
4. **Purge Obsolete / Banned Legacy Parts:** Override older template part numbers with current Principal Engineer mandates (see [schematic-and-components.md](schematic-and-components.md)) *(real leaks caught: `B0505S-1WR3` SIP-4 `0.84 mm` gap instead of mandatory **`B0505XT-1WR3` SMD** `3.88 mm` gap; `Bourns 2036-09-SM` 90V GDT instead of **`2036-23-SM` 230V CM-Only**; `AOD403` `-30V` P-FET instead of **`Vishay SQJ461EP` `-100V`**)*.
5. **Audit Actual Rails, Connectors & Enclosure Family:** Confirm whether `+3V8_RF`, `±15VA`, `+5V_ISO`, `ETH_SHIELD`, `CAN`, or `Relay` truly belong on the SKU before adding sheets, connectors, or `PWR_FLAG`. Do not copy enclosure-specific items across families *(e.g., `Opsi A` ADAM `SW_MODE 12.4 mm` riser does not apply to mini sensor enclosures `R2`/`N5`)*.
6. **Sanitize Revision & QA Strings:** Never copy legacy PCB revision text onto 3D enclosures or 1:1 stickers, and keep all physical verification rows **`PENDING`**.

---

## 6. QA Honesty & Anti-Stale Policy

- **CAD != Lab Proof:** Passing ERC (`0` violations), DRC (`0` errors, `0` unconnected, `0` parity mismatch), and OpenCASCADE (`100%` B-Rep valid, `0.0 mm³` interference) proves **CAD/prototype readiness ONLY**.
- **Mandatory `PENDING` Status:** Never claim physical, thermal, dielectric/hi-pot, EMC/IEC 61000-4-x surge, mechanical fit, or regulatory compliance from CAD/simulation checks. Every physical lab verification row in `docs/verification.md` **MUST remain `PENDING`** until real hardware is tested and measured evidence is logged.
- **Anti-Stale Metrics Rule:** Never copy component counts, ERC/DRC totals, BOM/CPL line counts, or enclosure mass/volume from a prior revision or memory. Always re-read numbers directly from the latest generated `erc.json`, `drc.json`, `BOM`/`CPL`, and `checks.json` before updating `README.md` or `CHANGELOG.md`.

---

## 7. Repo & Workflow DO / DON'T

| DO (Mandatory) | DON'T (Strictly Forbidden) |
| :--- | :--- |
| Use lowercase for every primary directory (`pcb/`, `manufacturing/`, `docs/`, `firmware/`, `out/`, `cad/`, `rev-<x>/`). | Mix casing (`Manufacturing/` vs. `manufacturing/`) or duplicate folders (`pcb/renders/` vs. `pcb/rev-e/renders/`). |
| Keep every `pcb/rev-<x>/` self-contained with `${KIPRJMOD}` in `fp-lib-table` & `sym-lib-table`. | Overwrite/mix revisions or store absolute personal paths, API keys, or credentials anywhere in the repo. |
| Enforce `1 Product / 1 Revision = 1 Branch` and keep `.gitignore` active for backups, scratch, and FreeRouting transients. | Commit `rebuild-*`, `tmp-*`, `*.bak`, `*-backups/`, `*.lck`, `*.dsn`, `*.ses`, `*.rules`, `freerouting.log`, or multi-product PRs. |
| Stop at Phase 0 for human sign-off on `requirements.md` + `MECHANICAL-CONTRACT.md` and pass each Gate 1–6 sequentially with raw CLI evidence. | Skip phases, bundle Schematic + PCB + CAD into one unverified jump, or add ERC/DRC exclusions. |
| Regenerate `out/gerber/*`, `*-Gerber-REVIEW.zip`, `manufacturing/rev-<x>/*`, and `drc.json` atomically from the same `*.kicad_pcb` commit. | Ship/commit Gerber ZIPs, fab BOM/CPL, or DRC reports generated from an older board revision. |
| Filter `pcb_requirement/` guides against `GSPE-REQUIREMENT.md`, PDF datasheet, and Principal Engineer bans before designing. | Blindly copy boilerplate sections (`U_RF1/J_SIM`, `GbE`, `B0505S`, `GDT 90V`, `AOD403`) into unrelated SKUs. |
| Leave all physical/thermal/hi-pot/EMC lab tests as `PENDING` in `docs/verification.md` until measured in Phase 7. | Mark lab, EMC, hi-pot, thermal, or certification items `PASS` based on ERC/DRC/B-Rep results. |
