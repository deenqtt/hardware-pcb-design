# KiCad 10 Presets, Custom `.kicad_dru` Syntax & Hybrid FreeRouting Guide

> **Scope:** Phase 1–3 configuration reference for GSPE KiCad 10 (`10.0.9`) projects: the 6 verified GSPE preset packages (`templates/kicad10-presets/01`–`06`), non-negotiable KiCad 10 `.kicad_dru` rule syntax, and the hybrid `KiCad 10 ↔ FreeRouting v2.6.0` autorouting workflow.

---

## 1. GSPE KiCad 10 Preset Packages (`01`–`06`)

The six GSPE profiles described here are internal and their template files are external to this repository. If you have an approved copy, record its version and verify it against the project requirements. Otherwise create a project-specific ruleset from reviewed electrical, safety and fab requirements. Validate the resulting custom rule syntax and DRC. For insulation requirements use the [project safety evidence](design-evidence.md) to select and justify the actual constraints.

### 1.1 Uniformly Locked Settings Across All 6 `.kicad_pro` Files

Every preset `.kicad_pro` locks the following baseline rules uniformly:

| Subsystem | Locked Configuration | Engineering Purpose |
|---|---|---|
| **Project Schema** | `meta.version: 3` | Native KiCad 10 project format |
| **ERC Severities** | `erc_exclusions: []`; **22 `error` rules** (incl. `isolated_pin_label`, `wire_dangling`, `label_dangling`, `unconnected_wire_endpoint`, `pin_not_connected`, `pin_not_driven`, `power_pin_not_driven`, `duplicate_reference`, `hier_label_mismatch`, `unannotated`); **22 `warning` rules** (incl. `single_global_label`) | Enforces real-wired schematics; automatically catches net-label-only soup and floating pins |
| **DRC Severities** | **40 `error` rules** (incl. `clearance`, `creepage`, `copper_edge_clearance`, `courtyards_overlap`, `hole_clearance`, `hole_to_hole`, `isolated_copper`, `items_not_allowed`, `shorting_items`, `solder_mask_bridge`, `starved_thermal`, `track_angle`, `track_dangling`, `via_dangling`, `unconnected_items`, `zones_intersect`) | Zero-tolerance layout gate |
| **Zone Defaults** | `remove_islands: 0` (**Remove islands: Always**), `min_thickness: 0.25 mm`, `min_clearance: 0.5 mm`, `min_island_area: 10.0 mm²`, `fill_mode: 0` (solid), `pad_connection: 1` (thermal relief, `0.5 mm` gap/spoke), `min_resolved_spokes: 2` | Eliminates floating copper slivers/EMI antennas while maintaining thermal relief defaults |
| **Teardrops** | Enabled on PTH pads, SMD pads, and vias (`td_onpthpad`, `td_onsmdpad`, `td_onvia = true`; `td_onroundshapesonly = false`; `td_ontrackend = false`; `height_ratio: 1.0`, `length_ratio: 0.5`, `maxheight: 2.0`, `maxlen: 1.0`, `on_pad_in_zone: false`) | Prevents pad/via neck fracture during thermal cycling & rework |
| **Mask & Drawing** | `solder_mask_to_copper_clearance: 0.0 mm`, `courtyard_line_width: 0.05 mm`, `board_outline_line_width: 0.15 mm` | Lets fab apply standard mask swell; crisp outline/courtyard geometry |
| **Netclasses + Auto-Assignment** | Regex/glob `netclass_patterns` auto-assign nets by name (`AC_L*`, `ISO_FIELD`, `RF_ANT*`, `ETH_TX*`, `PGND`, etc.) with **`+0.02 mm` DSN guard margin** above `.kicad_dru` clearance minimums | Ready for Specctra `.dsn` export to FreeRouting without post-SES rounding DRC errors |

> **Audit Harmonization Notes:**
> - **Silkscreen Text:** Presets `01`–`05` set DRC floor `min_silk_text_thickness = 0.12–0.14 mm` / height `0.75–0.80 mm` (Preset `06`: `0.15 / 1.00 mm`). Target `≥ 0.15 mm` stroke / `≥ 0.80–1.00 mm` height wherever space permits so fab silkscreen remains legible.
> - **BOM Export Fields:** The stock `.kicad_pro` files retain KiCad default `bom_settings.fields_ordered`; ensure project BOM generation scripts explicitly export `MPN`, `LCSC`, `DNP`, and `BOM_Note` per manufacturing spec.
> - **2-Layer JLCPCB Via Surcharge:** Presets `01`–`05` allow `0.20–0.25 mm` via drills (free on 4L+ JLCPCB). On **2-layer** JLCPCB boards, minimum no-surcharge drill is **`0.30 mm`**—use `0.60 / 0.30 mm` vias on 2L designs to avoid extra fees.

---

### 1.2 Complete 6-Preset Selection Matrix

| # | Preset Folder & Base Filename | Layers / Stackup & Voltage Class | Fab Min (`tw / clr / via / drill / ann / h2h / edge`) mm | Key Isolation, Clearance, Slot & Safety Rules (`.kicad_dru`) | Net Classes (`clr / tw / via` mm) & Auto-Patterns | Target GSPE SKUs |
|---|---|---|---|---|---|---|
| **01** | `01-low-voltage-sensor-2L-4L/`<br>`GSPE-Preset-01-LV-Sensor` | `2L / 4L` SELV `≤ 24 VDC` compact sensor | `0.127 / 0.15 / 0.45 / 0.25 / 0.10 / 0.50 / 0.40` | `POWER_LV \|\| PLANE_PWR ≥ 0.20`; `SURGE_EXT` clr `≥ 0.25`, tw `≥ 0.25`; `CHASSIS_SHLD ≥ 0.30` | `Default` (`0.17/0.16/0.5-0.25`), `PLANE_GND` (`GND,AGND,DGND,PGND`), `PLANE_PWR` (`+3V3*,+5V*`), `POWER_LV` (`0.22/0.6`: `+12V*,+24V*,VIN*,VBUS*`), `RS485_120R` (`dp 0.25/0.2`: `*RS485*,*CANH/L*,*1WIRE*`), `SURGE_EXT` (`0.28/0.3`: `*_EXT,*FUSED*,*TVS*`), `CHASSIS_SHLD` (`0.30/0.6`: `*SHIELD*,*CHS_GND*,*PE_*`) | `DX2-T1/T1H1/VBR/PIR`, `AP9335T/TH`, `NBES0301–0308`, `AMS/AMT` |
| **02** | `02-industrial-isolated-4L/`<br>`GSPE-Preset-02-Industrial-Iso-4L` | `4L` (`JLC04161H-7628`, `1.6 mm` ENIG), `24 VDC` + `2.5 kVrms` isolation | `0.127 / 0.15 / 0.45 / 0.25 / 0.125 / 0.50 / 0.40` | `POWER_24V \|\| SURGE_EXT \|\| PLANE_PWR ≥ 0.20`; `CHASSIS_PE ≥ 0.30`; **`ISO_FIELD ↔ Host ≥ 2.40`**; **`ISO_BUS ↔ Host ≥ 2.40`** | `Default` (`0.17/0.16/0.5-0.25`), `PLANE_GND` (`PGND,MCU_GND,GND`), `PLANE_PWR` (`3V3P,+3V3,5VP,+5V`), `POWER_24V` (`0.27/0.6`: `*24V*,*VIN*,*SW_5V*,*FUSED*`), `ETH_DIFF_100R` (`dp 0.18/0.15`: `*ETH_TX/RX*,*MDI_*`), `RMII_50R` (`0.20/0.35`: `*RMII*,*RMCLK*,*REF_CLK*`), `RS485_CAN_120R` (`dp 0.25/0.2`: `*RS485*,*CANH/L*,*ALINK*`), `ISO_FIELD` (`AGND,FIELD_GND,3V3A,5VA,*ISO_DI/DO/AI/RTD*`), `ISO_BUS` (`GND_485,+5V_485,GND_CAN,+5V_CAN,*ISO485/CAN*`), `SURGE_EXT` (`*_EXT`), `CHASSIS_PE` (`0.32/0.8`) | All 22 Advantech ADAM (`GSPE-60xx/62xx/63xx`), `NBPD0150/155/171/175`, `AP9520TH`, `DX2` Hubs/SmartLock, PLC/RIO |
| **03** | `03-poe-and-telco-48v-4L-6L/`<br>`GSPE-Preset-03-PoE-Telco-48V` | `4L / 6L` PoE/PoE+ (`802.3af/at`, `1.5 kVrms`) & Telco `±48 VDC` / EV `9–90 V` | `0.127 / 0.15 / 0.45 / 0.25 / 0.125 / 0.50 / 0.40` | Intra-48V (`POE_PRI_48V \|\| TELCO_48V_IN`) clr `≥ 0.50`, tw `≥ 0.60`; **`POE_PRI_48V ↔ SELV ≥ 2.50`**; **`TELCO_48V_IN ↔ SELV ≥ 2.50`**; **`ISO_BUS ≥ 2.40`**; `CHASSIS_PE ≥ 0.40` | `Default` (`0.17/0.16/0.45-0.25`), `PLANE_GND`, `PLANE_PWR`, `GbE_DIFF_100R` (`dp 0.18/0.15`: `*MD0..3*,*MIPI_*,*ETH_TX/RX*`), `POE_PRI_48V` (`0.55/0.8/0.8-0.4`: `*POE_PRI*,*VPORT*,*VDD/VSS_POE*,*54V_PSE*`), `TELCO_48V_IN` (`0.55/1.0/0.8-0.4`: `*48V_A/B*,*RTN_48V*,*TELCO_*,*EV_90V*`), `ISO_BUS` (`0.25/0.25`), `CHASSIS_PE` (`0.40/0.8`) | `NBWL0755`, `NBWL0756`, `NBPD0165` Camera, `SRC-0103`, `SRC-0803`, EV Tbox `9–90 V` |
| **04** | `04-ac-mains-240v-isolated/`<br>`GSPE-Preset-04-AC-Mains-240V` | `2L / 4L` AC Mains `100–240 VAC` Reinforced (`IEC 62368-1`) + **Mandatory `2.0 mm` milled slot** on `Edge.Cuts` | `0.15 / 0.15 / 0.50 / 0.25 / 0.125 / 0.50 / 0.50` (`1.00` AC edge) | **`AC L ↔ N ≥ 3.00`**; **`AC ↔ PE ≥ 3.20`**; **`AC ↔ SELV ≥ 6.40`**; `AC_MAINS_240V` tw `≥ 1.50`; `AC_RELAY_10A` tw `≥ 3.00`; AC edge `≥ 1.00` | `Default` (`0.17/0.16/0.5-0.25`), `PLANE_GND`, `PLANE_PWR`, `GbE_DIFF_100R` (`dp 0.18/0.15`), `POE_54V_SEC` (`0.55/0.8`: `*54V*,*POE_*`), `AC_MAINS_240V` (`3.2/2.0/1.2-0.6`: `AC_L*,AC_N*,*MAINS_L/N*,*HV_DC_PRI*,*RECT_PRI*`), `AC_RELAY_10A` (`3.2/4.0/1.4-0.8`: `*C13_OUT*,*RLY_AC*,*SW_OUTLET*`), `PE_CHASSIS` (`0.5/1.5/1.0-0.5`: `PE,PE_CHASSIS,*EARTH*,*CHS_GND*`) | `NBRK0250A`, `NBRK0750`, `NBAC0303` PoE Injector, `SRC-0100/0102/0800`, Industrial PSU, Relay `250 VAC` |
| **05** | `05-rf-wireless-2g4-4g-5g/`<br>`GSPE-Preset-05-RF-Wireless-4L` | `4L` (`JLC04161H-3313`, `0.10 mm` prepreg for `50 Ω` RF), `2.4G / 4G / 5G / NFC` | `0.127 / 0.13 / 0.45 / 0.20 / 0.10 / 0.45 / 0.35` *(routed/tab-route only; not V-cut)* | **`RF_50R_CPWG`** tw `min 0.32 / opt 0.36 / max 0.42`, clr `≥ 0.18`; `POWER_RF_CLEAN \|\| PLANE_PWR ≥ 0.20`; via fence `0.45/0.20` | `Default` (`0.15/0.15/0.45-0.20`), `PLANE_GND` (`GND,RF_GND`), `PLANE_PWR` (`+3V3*,+1V8*,+5V*,VBAT*`), `RF_50R_CPWG` (`0.18/0.36/0.45-0.20`: `*RF_ANT*,*RF_2G4*,*LTE/5G/GNSS_ANT*,*ANT_FEED*`), `USB_DIFF_90R` (`dp 0.22/0.16`: `*USB_DP/DM/D+/D-*`), `NFC_13M56_ANT` (`0.25/0.4`: `*NFC_TX/RX*,*RFID_ANT*`), `POWER_RF_CLEAN` (`0.22/0.4`: `*VDD/VDDA_RF*,*3V8_MODEM*`) | `NBWC100U`, `NBWS100T/H`, `NBPD0180`, `NBHN1356`, SLINK `4G/5G` Router & DTU |
| **06** | `06-high-voltage-drive-380v-750v/`<br>`GSPE-Preset-06-HV-Drive-380V-750V` | `4L` **`2 oz` Cu** heavy copper, `380–480 VAC` 3-Ph / `750 VDC` + **Mandatory `3.0 mm` milled slot + conformal coating** | `0.18 / 0.18 / 0.60 / 0.30 / 0.15 / 0.55 / 0.60` (`1.50` HV edge) | **`HV Phase ↔ Phase ≥ 4.50`**; **`HV ↔ PE ≥ 5.00`**; **`HV ↔ Logic ≥ 8.00`** (excl. `GATE_DRV_ISO`); **`STO_SAFETY` dual-ch `≥ 0.50`**; HV edge `≥ 1.50` | `Default` (`0.20/0.20/0.6-0.3`), `PLANE_GND`, `PLANE_PWR` (`+3V3*,+5V*,+15V*,+24V*`), `STO_SAFETY` (`0.50/0.3`: `*STO1*,*STO2*,*SAFE_TORQUE*`), `GATE_DRV_ISO` (`0.50/0.4`: `*GATE_U/V/W*,*IGBT_G*,*SIC_G*`), `HV_3PH_DCBUS` (`4.6/3.0/1.4-0.8`: `*DC_BUS+/-*,*HV_750V*,*AC_R/S/T*,*PHASE_U/V/W*`), `PE_CHASSIS` (`0.6/2.0/1.2-0.6`) | `MV520/MV800`, `SMARC-2E`, `M5/M6` Servo, `Smile3000` Elevator, `MV600Tr 750 VDC` |

---

### 1.3 How to Apply Presets

#### A. New Project (Fastest — 30 Seconds)
1. Copy both `<Preset>.kicad_pro` and `<Preset>.kicad_dru` from the selected preset folder into `pcb/rev-a/`.
2. Rename both files to match your project basename **character-for-character** (e.g., `GSPE-NB-750.kicad_pro` and `GSPE-NB-750.kicad_dru`).
3. Open `<PROJECT>.kicad_pro` in KiCad 10—ERC, DRC, Net Classes, auto-patterns, Zone defaults, teardrops, and Custom DRU rules are immediately active.

#### B. Existing Project (GUI Import)
1. **Schematic / ERC:** Open Schematic Editor → `File → Schematic Setup...` → `Import Settings from Another Schematic...` → select `<Preset>.kicad_pro` → check **Electrical Rules (ERC)** and **Formatting / Net Classes** → **Import Settings**.
2. **Board / DRC / Netclasses:** Open PCB Editor → `File → Board Setup...` → `Import Settings from Another Board...` → select `<Preset>.kicad_pro` → check **Constraints**, **Net Classes**, **Pre-defined Sizes**, and **Violation Severity** → **Import Settings**.
3. **Custom DRU:** Copy `<Preset>.kicad_dru` into the PCB folder and rename it identically to `<PROJECT>.kicad_dru` (must match `<PROJECT>.kicad_pcb`), then verify in `Board Setup → Design Rules → Custom Rules → Check Rule Syntax` → must report **`No syntax errors`**.

#### C. Composite / Multi-Domain Product Rule (Observable Selection Predicate)
When one PCB combines multiple voltage/interface domains (e.g., `NBRK0750` = `240 VAC` Mains + `4× PoE+` + isolated CAN + RF):
1. **ALWAYS start from the preset with the HIGHEST voltage / strictest isolation class** (Precedence: `06 HV 750V` > `04 AC 240V` > `03 PoE/48V` > `02 Industrial Iso` > `05 RF Wireless` > `01 LV Sensor`).
2. Append only the secondary domain `.kicad_dru` rule blocks (e.g., `Galvanic_Isolation_Bus_to_Host_2.4mm` from Preset `02` or `RF_50R_CPWG_Geometry_Guard` from Preset `05`) to the bottom of `<PROJECT>.kicad_dru`.
3. Add the corresponding Net Classes and `netclass_patterns` in `Board Setup → Net Classes` and re-run `kicad-cli pcb drc` to verify zero compile errors.

---

## 2. KiCad 10 Custom `.kicad_dru` Syntax (Non-Negotiable)

> Violating the letter of these syntax rules causes silent or explicit DRU compilation failure (`"could not compile custom design rules"`), invalidating all safety isolation checks.

### 2.1 KiCad 10 Anti-Compile-Error Rules

1. **Mandatory Header:** First non-comment expression MUST be `(version 1)`.
2. **Use `hole_size` — NEVER `via_hole`:** KiCad 10 rejects `(constraint via_hole ...)` with a compile error. Always write `(constraint hole_size (min 0.25mm))`.
3. **NEVER write `A.Layer == B.Layer` in `clearance` rules:** KiCad 10 evaluates `clearance` per-layer automatically. Writing `A.Layer == B.Layer` triggers a DRU syntax/compile error.
4. **File Basename Parity:** The custom rules file MUST sit beside the board as `<PROJECT>.kicad_dru` matching `<PROJECT>.kicad_pcb` exactly.

### 2.2 Mandatory & Domain `.kicad_dru` Rule Blocks

```lisp
(version 1)

# 1. Standard Fab Minimum Features (adjust per preset / stackup)
(rule "Fab_Min_Features"
  (constraint track_width (min 0.127mm))
  (constraint clearance (min 0.15mm))
  (constraint via_diameter (min 0.45mm))
  (constraint hole_size (min 0.25mm))
  (constraint hole_to_hole (min 0.50mm))
)

# 2. Copper-to-Board-Edge / Milled Slot Clearance
(rule "Copper_to_Board_Edge"
  (condition "A.Type == 'Track' || A.Type == 'Zone'")
  (constraint edge_clearance (min 0.40mm))
)

# 3. Power Rail & Connector-Upstream Surge Clearance
(rule "Power_and_Surge_Clearance"
  (condition "A.NetClass == 'POWER_24V' || A.NetClass == 'SURGE_EXT' || A.NetClass == 'PLANE_PWR'")
  (constraint clearance (min 0.20mm))
)

# 4. Chassis / Shield / Functional Earth Clearance
(rule "Chassis_Shield_Clearance"
  (condition "A.NetClass == 'CHASSIS_PE' || A.NetClass == 'CHASSIS_SHLD'")
  (constraint clearance (min 0.30mm))
)

# 5. High-Current Rail Minimum Track Width (enable when load > 2 A)
(rule "High_Current_Rail_Width"
  (condition "A.Type == 'Track' && (A.NetName == 'PWR_OUT+' || A.NetName == 'PWR_OUT-')")
  (constraint track_width (min 1.0mm))
)

# 6A. Galvanic Isolation Domain (Preset 02: 2.40 mm; Preset 03 PoE/48V: 2.50 mm)
(rule "Galvanic_Isolation_Field_to_Host_2.4mm"
  (condition "A.NetClass == 'ISO_FIELD' && B.NetClass != 'ISO_FIELD' && A.Net != B.Net")
  (constraint clearance (min 2.40mm))
)

# 6B. AC Mains 240 VAC Reinforced Isolation (Preset 04 — pair with 2.0 mm milled slot!)
(rule "AC_Mains_Line_to_Neutral_3.0mm"
  (condition "(A.NetClass == 'AC_MAINS_240V' || A.NetClass == 'AC_RELAY_10A') && (B.NetClass == 'AC_MAINS_240V' || B.NetClass == 'AC_RELAY_10A') && A.Net != B.Net")
  (constraint clearance (min 3.00mm))
)
(rule "AC_Mains_to_PE_Basic_3.2mm"
  (condition "(A.NetClass == 'AC_MAINS_240V' || A.NetClass == 'AC_RELAY_10A') && B.NetClass == 'PE_CHASSIS'")
  (constraint clearance (min 3.20mm))
)
(rule "AC_Mains_to_SELV_Reinforced_6.4mm"
  (condition "(A.NetClass == 'AC_MAINS_240V' || A.NetClass == 'AC_RELAY_10A') && B.NetClass != 'AC_MAINS_240V' && B.NetClass != 'AC_RELAY_10A' && B.NetClass != 'PE_CHASSIS' && A.Net != B.Net")
  (constraint clearance (min 6.40mm))
)

# 6C. HV 380-480 VAC / 750 VDC Drive & Dual-Channel STO (Preset 06 — pair with 2 oz Cu + 3.0 mm slot!)
(rule "HV_Phase_to_Phase_4.5mm"
  (condition "A.NetClass == 'HV_3PH_DCBUS' && B.NetClass == 'HV_3PH_DCBUS' && A.Net != B.Net")
  (constraint clearance (min 4.50mm))
)
(rule "HV_to_PE_Basic_5.0mm"
  (condition "A.NetClass == 'HV_3PH_DCBUS' && B.NetClass == 'PE_CHASSIS'")
  (constraint clearance (min 5.00mm))
)
(rule "HV_to_SELV_Logic_Reinforced_8.0mm"
  (condition "A.NetClass == 'HV_3PH_DCBUS' && B.NetClass != 'HV_3PH_DCBUS' && B.NetClass != 'PE_CHASSIS' && B.NetClass != 'GATE_DRV_ISO' && A.Net != B.Net")
  (constraint clearance (min 8.00mm))
)
(rule "STO_Dual_Channel_Separation_0.5mm"
  (condition "A.NetClass == 'STO_SAFETY' && B.NetClass == 'STO_SAFETY' && A.Net != B.Net")
  (constraint clearance (min 0.50mm))
)
```

### 2.3 Exact Gate 3 DRC Command (KiCad 10)

```bash
kicad-cli pcb drc \
  --refill-zones \
  --save-board \
  --all-track-errors \
  --schematic-parity \
  --severity-all \
  --exit-code-violations \
  --format json \
  -o rev-<x>-drc.json \
  <PROJECT>.kicad_pcb
```

**Mandatory Gate 3 Pass Criteria (`rc == 0`):**
- **`0`** custom `.kicad_dru` compile errors (confirm zero `"could not compile custom design rules"` entries).
- **`0`** DRC errors (including `all-track-errors`).
- **`0`** unconnected items.
- **`0`** schematic parity mismatches.
- **`0`** silkscreen warnings (unless an explicit connector-overhang waiver is documented), and board saved with all zones **filled**.

---

## 3. Hybrid Routing Guide: KiCad 10 + FreeRouting (`v2.6.0`)

> **Core Principle:** FreeRouting is a productivity router for **general digital / low-speed nets only**—NEVER a substitute for power integrity, signal integrity, RF, or safety isolation engineering. Every critical trace MUST be manually routed and locked before `.dsn` export, and the final board MUST pass Gate 3 `kicad-cli pcb drc`.

### 3.1 Local Toolchain & Prerequisites

| Component | Local Verified Path / Version | Role |
|---|---|---|
| **KiCad 10 CLI** | `kicad-cli` **`10.0.9`** (`10.0.9~ubuntu24.04.1`) | Official Gate 3 DRC (`--refill-zones --save-board`) & fab exports |
| **`gspe-python`** | `~/.local/bin/gspe-python` (Python `3.12.3` + `pcbnew 10.0.9`) | Programmatic `pcbnew.ExportSpecctraDSN`, `pcbnew.ImportSpecctraSES`, `pcbnew.ZONE_FILLER`, `pcbnew.SaveBoard` |
| **FreeRouting** | `~/.local/bin/freerouting` → `exec java -Xmx4g -jar ~/.kicad-mcp/freerouting.jar "$@"` (**`v2.6.0`**, JDK `≥ 17`) | Headless / GUI Specctra autorouting & post-route optimization |

*(Windows staff equivalents: `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe`, `C:\Program Files\KiCad\10.0\bin\python.exe`, JDK 17/21, and `java -Xmx4g -jar freerouting.jar` or KiCad PCM FreeRouting plugin.)*

---

### 3.2 Mandatory Pre-Route Manual & Lock List (BEFORE `.dsn` Export)

Complete and lock (`Right-Click → Locking → Lock` / `(locked yes)`) **all 6 categories** in KiCad 10 before exporting `.dsn`:

| # | Critical Category | Why FreeRouting Must NEVER Route It | Mandatory Manual Action Before `.dsn` Export |
|---|---|---|---|
| **1** | **SMPS Power Hot-Loops & Kelvin Sense** (`C_IN → Buck/Flyback → L → C_OUT`, `FB`, `C_BOOT`) | Autorouter stretches `SW` nodes and routes `FB` next to inductors → EMI failure & loop oscillation | Route maximally compact (`< 10 mm²`, `0` vias in hot loop) with wide traces/polygons; Kelvin-sense `FB` from `C_OUT+` away from `SW`; **Lock** |
| **2** | **Connector-Upstream ESD/TVS Protection** (`Pin → Fuse/PTC → TVS → CMC → IC`) | Autorouter creates T-stubs to TVS pads, letting surge/ESD energy bypass directly into the IC | Route straight **flow-through across TVS pads first** (`0` T-stubs), trace width `≥ 0.25–0.30 mm`; **Lock** |
| **3** | **Differential Pairs & RF** (`100 Ω` GbE/MIPI, `90 Ω` USB, `120 Ω` RS-485/CAN, `50 Ω CPWG` `2.4G/4G/5G`) | Autorouter splits pairs, breaks skew/length matching, and violates CPWG ground coplanarity | Route with KiCad 10 **Interactive Diff-Pair Router** (+ stitched via fence for RF `50 Ω CPWG`); **Lock** |
| **4** | **AC Mains `240 V` (`≥ 6.4 mm`), HV `380–750 V` (`≥ 8.0 mm`) & Galvanic Isolation Moats (`2.4–4.0 mm`)** | **Specctra `.dsn` does NOT read `.kicad_dru`!** FreeRouting will bridge isolation barriers | Manually route AC/HV traces (`≥ 1.5–2.0 mm` AC / `≥ 3.0 mm` HV), add `Edge.Cuts` milled slot, place **4-layer Rule Area Keepout** (`tracks + vias + copperpour not_allowed`) across the moat; **Lock** |
| **5** | **Crystals (`XTAL`) & Precision Sensors** (`TMP117/SHT45`, RTD, `VREF`, `4–20 mA`) | Long XTAL traces fail oscillation/EMC; heat-conducting traces ruin `SHT45`/RTD accuracy | Route ultra-short (`2–5 mm`, `0` vias) + stitched GND guard ring + `1.5 mm` thermal relief slots; **Lock** |
| **6** | **Solid Plane Fanout (`In1.Cu`/`In2.Cu`) & Fast Clocks/Buses (`SPI ≥ 10 MHz`, `RMII`, `QSPI`, `SDIO`)** | Autorouting on `In1.Cu` tears the GND return path; autorouting fast clocks causes crosstalk & impedance jumps | Place short manual fanout vias to `In1.Cu`/`In2.Cu` and **Lock**; manually pre-route & **Lock** fast clocks/buses (`SPI ≥ 10 MHz`, `RMII`, `QSPI`, `SDIO`) on `F.Cu` over solid `In1.Cu` GND; **disable `In1.Cu` & `In2.Cu`** in FreeRouting |

---

### 3.3 Critical Specctra `.dsn` Blind Spot & Layer Configuration

**CRITICAL FACT:** Specctra `.dsn` **ONLY exports `Board Setup → Design Rules → Net Classes` and `Rule Areas / Keepouts`**. It **completely ignores `.kicad_dru` custom rules**.

Perform **all 3 safeguards** before every `.dsn` export:
1. **Mirror rules into Net Classes:** Copy every netclass track width, clearance, and via size into `Board Setup → Net Classes`.
2. **Apply `+0.015` to `+0.025 mm` (`+0.02 mm` default) DSN Guard Margin:** Set Netclass clearances in KiCad `+0.02 mm` tighter than `.kicad_dru` floors (e.g., DRU `0.15 mm` → DSN `0.17 mm`; `hole_to_hole ≥ 0.55 mm` for `0.50 mm` DRU) so FreeRouting coordinate rounding never triggers post-SES DRC violations.
3. **Place Explicit 4-Layer Rule Area Keepouts (`F.Cu`, `In1.Cu`, `In2.Cu`, `B.Cu` — `tracks`, `vias`, `copperpour = not_allowed`):** Cover every galvanic/AC/HV isolation moat, RJ45 magnetics core (`ISO_J1_MAGNETICS`), RF antenna keepout, and mounting hole boss `H1..Hn`.

#### Standard 4-Layer Netclass Reference Before `.dsn` Export

| Net Class | DSN Clearance (`+0.02 mm` Guard) | Track Width | Via (`Dia / Drill`) | FreeRouting Treatment |
|---|---:|---:|---:|---|
| **`Default`** *(general signals)* | `0.17 mm` | `0.16 mm` | `0.50 / 0.25 mm` | Autorouted on **`F.Cu` & `B.Cu` ONLY** |
| **`POWER_LV`** (`5V`, `12V`, `24V`) | `0.25 mm` | `0.50–0.80 mm` | `0.60 / 0.30 mm` | Trunks manual & **Locked**; minor branches allowed |
| **`SURGE_EXT`** *(connector upstream)* | `0.30 mm` | `0.30 mm` | `0.60 / 0.30 mm` | **MANDATORY Pre-Route Manual & Lock** |
| **`DIFF_100R / RF_50R`** | `0.20 mm` | `0.18–0.36 mm` | `0.45 / 0.25 mm` | **MANDATORY Pre-Route Manual & Lock** |
| **`PLANE_GND / PLANE_PWR`** | `0.20 mm` | `0.30 mm` | `0.50 / 0.25 mm` | **Ignore in FreeRouting** + manual short fanout vias to `In1.Cu`/`In2.Cu` |
| **`AC_MAINS_240V`** *(if present)* | `≥ 3.20–6.40 mm` | `≥ 2.00 mm` | `THT` or `1.0 / 0.5 mm` | **MANDATORY Pre-Route Manual & Lock** + 4L Keepout |

**MANDATORY Layer Restriction:** In FreeRouting, **ALWAYS disable (`Uncheck`) `In1.Cu` (GND) and `In2.Cu` (PWR)**. Route **ONLY on `F.Cu` (Preferred Direction: Horizontal) and `B.Cu` (Preferred Direction: Vertical)** (or swap H/V to match dominant connector axis) so internal planes stay intact and via counts stay minimal.

---

### 3.4 Execution: GUI Flow vs. Headless CLI Flow (`v2.6.0`)

#### Option A — GUI Flow (Interactive)
1. Confirm `Edge.Cuts` is closed, placement has `0` overlap, all 6 critical categories are **Locked**, and 4L keepouts are placed.
2. In KiCad 10 PCB Editor: `File → Export → Specctra DSN...` → save `<PROJECT>.dsn` in a scratch/gitignored folder.
3. Launch `freerouting` (or PCM plugin) and open `<PROJECT>.dsn`.
4. Open `Parameter → Autoroute`:
   - **Active Layers:** Check **`F.Cu`** and **`B.Cu`** ONLY; **Uncheck `In1.Cu` and `In2.Cu`**.
   - **Preferred Directions:** `F.Cu = Horizontal`, `B.Cu = Vertical` (orthogonal).
   - Enable **Postroute Optimization**.
5. Click **Autorouter** and run until `0` unrouted (or stop once passes plateau).
6. Export session: `File → Export Specctra Session File...` → save `<PROJECT>.ses`.
7. In KiCad 10 PCB Editor: `File → Import → Specctra Session...` → select `<PROJECT>.ses`.
8. Press **`B`** (*Fill All Zones*) and save (`Ctrl+S`).

#### Option B — Headless CLI Flow (Local Linux Toolchain)

```bash
# Run in a scratch/tmp directory outside git-tracked production files
PCB="/abs/path/to/pcb/rev-a/<PROJECT>.kicad_pcb"
TMP="/tmp/gspe_fr_$(basename "${PCB%.kicad_pcb}")"
mkdir -p "$TMP"

# 1. Export Specctra DSN via gspe-python (pcbnew 10.0.9)
gspe-python -c "
import pcbnew
b = pcbnew.LoadBoard('$PCB')
assert pcbnew.ExportSpecctraDSN(b, '$TMP/board.dsn'), 'DSN export failed'
"

# 2. Run FreeRouting v2.6.0 headless (-Xmx4g is built into ~/.local/bin/freerouting)
freerouting \
  --gui.enabled=false \
  -de "$TMP/board.dsn" \
  -do "$TMP/board.ses" \
  -mp 100 \
  -mt 4 \
  -is sequential \
  --router.autorouter.ignore_net_classes PLANE_GND,PLANE_PWR

# 3. Import Specctra SES + Refill Zones + Save Board
gspe-python -c "
import pcbnew
b = pcbnew.LoadBoard('$PCB')
assert pcbnew.ImportSpecctraSES(b, '$TMP/board.ses'), 'SES import failed'
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard('$PCB', b)
"

# 4. If KiCad MCP Server is open on this board, call reload_board before any MCP read/export!

# 5. Mandatory Gate 3 KiCad 10 CLI DRC
kicad-cli pcb drc --refill-zones --save-board --all-track-errors \
  --schematic-parity --severity-all --exit-code-violations \
  --format json -o "$(dirname "$PCB")/rev-a-drc.json" "$PCB"
```

#### FreeRouting `v2.6.0` Valid CLI Flags & Critical Caveats (Verified on Local Binary)

| Flag | Purpose |
|---|---|
| `-de <in.dsn>` | Load Specctra `.dsn` input (**both `-de` and `-do` are required** when `--gui.enabled=false`) |
| `-do <out.ses>` | Save Specctra `.ses` output (or `.dsn`/`.scr`) |
| `-dr <custom.rules>` | Optional additional Specctra `.rules` file (e.g., to restrict active routing layers in headless mode) |
| `-mp <N>` | Max autoroute passes (recommended **`60–150`**; default stop prevents infinite loops) |
| `-mt <N>` | Thread count for route optimization (default: `CPU cores - 1`) |
| `-is sequential\|prioritized` | Item-selection strategy for route optimization (default: `sequential`) |
| `-di <dir>` / `-l <en\|de\|zh>` | Default design directory / UI language |
| `--gui.enabled=false` | Full headless execution |

> **CRITICAL Local FreeRouting `v2.6.0` Caveats:**
> 1. **`-inc` is NOT in `v2.6.0 -h` and is DEPRECATED:** Passing `-inc` emits `WARN The '-inc' command-line flag is deprecated... use '--router.autorouter.ignore_net_classes' instead`. Use `--router.autorouter.ignore_net_classes`, manual plane fanout + lock, layer exclusion via `.rules`, or verify flag behavior before relying on it.
> 2. **NEVER invoke `freerouting --version`:** `--version` is unsupported and causes FreeRouting to load `tutorial_board.dsn` instead of printing a version! Use `freerouting -h` to check version and flags.
> 3. **Do NOT brute-force `-mp 500`:** If **1–5 nets remain unrouted after 100 passes**, stop immediately. Return to KiCad, adjust congested placement or IC rotation, or manually route 2–3 unblocking nets—raising pass count to 500 degrades trace quality and rarely resolves placement congestion.

---

### 3.5 Mandatory 7-Step Post-Routing Hygiene & Cleanup

An imported `.ses` file is **NEVER fabrication-ready** until all 7 checks pass:

1. **Verify `In1.Cu` Solid GND Plane Integrity:** Isolate `In1.Cu` in Layer Manager; confirm **`0`** stray autorouted signal tracks cut across the ground return path.
2. **Verify Isolation Moats & Magnetic/RF Keepouts:** Confirm **`0`** tracks and **`0`** vias encroach on galvanic (`≥ 2.4 mm`), PoE (`≥ 2.5 mm`), AC (`≥ 6.4 mm`), HV (`≥ 8.0 mm`), `ISO_J1_MAGNETICS`, or RF antenna keepouts.
3. **Add Via Stitching & Thermal Vias:** FreeRouting places neither. Add perimeter and open-area GND stitching vias (`0.50/0.25 mm` or `0.60/0.30 mm` binding `F.Cu ↔ In1.Cu ↔ B.Cu` per ground domain) and thermal via arrays under power/QFN exposed pads (verify `TAB` net—e.g., `1117` LDO `TAB = VOUT`, NOT `GND`!).
4. **Trace Hygiene Cleanup:** Enforce `45°` mitered corners (no `90°` bends), eliminate acute angles (`< 85°` acid traps), remove micro-jogs (`< 0.15 mm`), merge colinear segments, and purge duplicate/dangling stubs caught by `--all-track-errors`.
5. **Refill & Save All Zones Filled:** Verify outer pours use `island_removal_mode 0` (*Remove islands: Always*), `min_thickness ≥ 0.25 mm`, and `connect_pads no` on `F.Cu` auxiliary ground pour (`clearance ≥ 0.35 mm`); refill and save board in **filled** state.
6. **Pass Gate 3 KiCad 10 CLI DRC:** Run the exact command in §2.3 and confirm `rc == 0` (`0` errors, `0` unconnected, `0` parity mismatch, `0` DRU compile errors).
7. **Git Hygiene (`.gitignore`):** **NEVER commit** FreeRouting intermediate files to production repositories. Ensure `.gitignore` contains:
   ```gitignore
   *.dsn
   *.ses
   *.rules
   freerouting.log
   ```

---

### 3.6 FreeRouting + KiCad 10 Troubleshooting Matrix

| Symptom | Root Cause | Fix |
|---|---|---|
| **Many `clearance` or `hole_to_hole` DRC errors after `.ses` import** | KiCad Netclass clearances were equal to (or narrower than) `.kicad_dru` floors, causing Specctra grid-rounding violations | Increase DSN Netclass `clearance` & `hole_to_hole` by **`+0.02 mm`** above `.kicad_dru` targets (`+0.015..+0.025 mm`), re-export `.dsn`, and re-route |
| **Autorouted tracks bridge galvanic (`2.4 mm`) or AC (`6.4 mm`) isolation moat** | Specctra `.dsn` ignores `.kicad_dru` custom rules | Add explicit **4-layer Rule Area Keepout** (`tracks`, `vias`, `copperpour = not_allowed`) over the entire moat before `.dsn` export |
| **GND / `3V3` nets snake across `F.Cu`/`B.Cu` or plane `In1.Cu` gets cut** | Plane layers left enabled in FreeRouting, or plane nets not fanned out / ignored | Disable `In1.Cu`/`In2.Cu` in FreeRouting (`F.Cu`/`B.Cu` only), drop short manual fanout vias to planes + lock, and pass `--router.autorouter.ignore_net_classes PLANE_GND,PLANE_PWR` |
| **1–5 pins stay unrouted after 100 passes** | Local placement congestion, bad IC rotation, or dense ratsnest crossing | **Do NOT increase `-mp` to 500.** Return to KiCad, rotate/re-space congested ICs, or manually route 2–3 blocking nets, then re-run |
| **FreeRouting crashes with `OutOfMemoryError` or stalls (>250 parts)** | Default JVM heap too small or too many active layers | Ensure `java -Xmx4g` (already default in `~/.local/bin/freerouting`), activate only `F.Cu`/`B.Cu`, and cap `-mp 100` |
| **KiCad MCP still shows old unrouted tracks after CLI `.ses` import** | MCP holds stale in-memory board state after external `pcbnew` file write | Call `reload_board` in MCP before running any MCP inspection, DRC, or export |
