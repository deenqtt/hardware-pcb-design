# KiCad 10 Project Rules, `.kicad_dru` Syntax & Hybrid FreeRouting Guide

> **Scope:** how to build a KiCad 10 ruleset for the board in front of you, the `.kicad_dru` syntax traps, and the KiCad ↔ FreeRouting workflow. `<kicad-python>` means an interpreter that imports `pcbnew`; find it with `scripts/detect_tools.py`. Flags were checked with KiCad 10.0.9 and FreeRouting 2.6.0. Recheck them with `--help` on another version.

---

## 1. Build the Project Ruleset

Use the ruleset named in the [project profile](../profiles/README.md) when there is one. Otherwise build it from these inputs, and write the source of each value next to it.

| Rule | Source |
|---|---|
| Track, space, via, hole, annular ring, edge, mask, silk | Capability page of the chosen fab for this layer count and copper weight, with date. Stay above the minimum when space allows |
| Clearance inside a low-voltage domain | Fab minimum and the voltage table (`pcb_calc.py clearance`), using the clamp or peak voltage |
| Clearance and creepage across a safety barrier | Product safety standard and safety analysis ([design evidence](design-evidence.md)). Never from a preset alone |
| Power track width and via count | `pcb_calc.py trace-width` and `via`, for the real current and allowed temperature rise |
| Impedance geometry | The fab's stackup and solver for the ordered stackup ID, cross-checked with `pcb_calc.py impedance` |
| Edge, slot and hole keepouts | Mechanical contract and fab process (routed or V-cut) |

### 1.1 Net classes
Create one class per electrical role, not per board. Typical roles: `Default`, `PLANE_GND`, `PLANE_PWR`, `POWER`, `SURGE_EXT` (connector to protection), `DIFF_<ohms>`, `RF_<ohms>`, `CHASSIS`, `ISO_<domain>`, `MAINS`. Assign nets with name patterns, then check that no net landed in the wrong class. Only create the classes the board needs.

When a board has several voltage domains, start from the strictest barrier and add the other domains to it.

### 1.2 Settings that hold for most boards

| Setting | Baseline |
|---|---|
| ERC and DRC severity | Unconnected, short, clearance, creepage, courtyard, hole and dangling items are errors. No exclusions without a written reason |
| Zones | `Remove islands: Always`; minimum thickness at or above the fab minimum (0.25 mm is a safe start); thermal relief on hand-soldered pads |
| Teardrops | On for vias and through-hole pads when the fab accepts them |
| Mask expansion | 0 in KiCad when the fab adds its own. Check the fab's guide |
| Silkscreen | Fab minimum for height and stroke as the DRC limit, larger where space allows |
| BOM fields | `MPN`, supplier number, `DNP`, `BOM_Note` |

### 1.3 Apply a ruleset
1. **New project:** put `<PROJECT>.kicad_pro` and `<PROJECT>.kicad_dru` beside the board. Both names must match the board name exactly.
2. **Existing project:** `File → Board Setup → Import Settings from Another Board`, and the same in the schematic editor. Copy and rename the `.kicad_dru`.
3. Open `Board Setup → Design Rules → Custom Rules → Check Rule Syntax`. It must report no errors. Then break one rule on purpose in a scratch copy and confirm that DRC reports it.

---

## 2. KiCad 10 Custom `.kicad_dru` Syntax

> Violating the letter of these syntax rules causes silent or explicit DRU compilation failure (`"could not compile custom design rules"`), invalidating all safety isolation checks.

### 2.1 KiCad 10 Anti-Compile-Error Rules

1. **Mandatory Header:** First non-comment expression MUST be `(version 1)`.
2. **Use `hole_size` — NEVER `via_hole`:** KiCad 10 rejects `(constraint via_hole ...)` with a compile error. Always write `(constraint hole_size (min 0.25mm))`.
3. **NEVER write `A.Layer == B.Layer` in `clearance` rules:** KiCad 10 evaluates `clearance` per-layer automatically. Writing `A.Layer == B.Layer` triggers a DRU syntax/compile error.
4. **File Basename Parity:** The custom rules file MUST sit beside the board as `<PROJECT>.kicad_dru` matching `<PROJECT>.kicad_pcb` exactly.

### 2.2 Example Rule Blocks

The syntax is the point here. **Every number is an example.** Replace it with the value from section 1 and delete the blocks the board does not need.

```lisp
(version 1)

# 1. Standard Fab Minimum Features (from the fab capability page)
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

# 6A. Galvanic isolation domain (example value)
(rule "Galvanic_Isolation_Field_to_Host_2.4mm"
  (condition "A.NetClass == 'ISO_FIELD' && B.NetClass != 'ISO_FIELD' && A.Net != B.Net")
  (constraint clearance (min 2.40mm))
)

# 6B. AC mains 240 VAC (example values; take the real ones from the safety analysis)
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

# 6C. 380-480 VAC / 750 VDC drive and dual-channel STO (example values)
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

**Gate 3 Pass Criteria (`rc == 0`):**
- **`0`** custom `.kicad_dru` compile errors (confirm zero `"could not compile custom design rules"` entries).
- **`0`** DRC errors (including `all-track-errors`).
- **`0`** unconnected items.
- **`0`** schematic parity mismatches.
- **`0`** silkscreen warnings (unless an explicit connector-overhang waiver is documented), and board saved with all zones **filled**.

---

## 3. Hybrid Routing Guide: KiCad 10 + FreeRouting (`v2.6.0`)

> **Core Principle:** FreeRouting is a productivity router for **general digital / low-speed nets only**—NEVER a substitute for power integrity, signal integrity, RF, or safety isolation engineering. Every critical trace MUST be manually routed and locked before `.dsn` export, and the final board MUST pass Gate 3 `kicad-cli pcb drc`.

### 3.1 Tools

Run `python3 scripts/detect_tools.py`. Routing needs `kicad-cli`, a `<kicad-python>` for DSN and SES files, and FreeRouting with a Java version it supports. Start FreeRouting from its jar with `java -Xmx4g -jar freerouting.jar` when there is no wrapper. The KiCad plugin manager also offers it. Without FreeRouting, route by hand.

---

### 3.2 Mandatory Pre-Route Manual & Lock List (BEFORE `.dsn` Export)

Complete and lock (`Right-Click → Locking → Lock` / `(locked yes)`) **all 6 categories** in KiCad 10 before exporting `.dsn`:

| # | Critical Category | Why FreeRouting Must NEVER Route It | Mandatory Manual Action Before `.dsn` Export |
|---|---|---|---|
| **1** | **SMPS Power Hot-Loops & Kelvin Sense** (`C_IN → Buck/Flyback → L → C_OUT`, `FB`, `C_BOOT`) | Autorouter stretches `SW` nodes and routes `FB` next to inductors → EMI failure & loop oscillation | Route maximally compact (`< 10 mm²`, `0` vias in hot loop) with wide traces/polygons; Kelvin-sense `FB` from `C_OUT+` away from `SW`; **Lock** |
| **2** | **Connector-Upstream ESD/TVS Protection** (`Pin → Fuse/PTC → TVS → CMC → IC`) | Autorouter creates T-stubs to TVS pads, letting surge/ESD energy bypass directly into the IC | Route straight **flow-through across TVS pads first** (`0` T-stubs), trace width `≥ 0.25–0.30 mm`; **Lock** |
| **3** | **Differential Pairs & RF** (`100 Ω` GbE/MIPI, `90 Ω` USB, `120 Ω` RS-485/CAN, `50 Ω CPWG` `2.4G/4G/5G`) | Autorouter splits pairs, breaks skew/length matching, and violates CPWG ground coplanarity | Route with KiCad 10 **Interactive Diff-Pair Router** (+ stitched via fence for RF `50 Ω CPWG`); **Lock** |
| **4** | **AC mains, high voltage & galvanic isolation barriers** | **Specctra `.dsn` does NOT read `.kicad_dru`!** FreeRouting will bridge isolation barriers | Manually route AC/HV traces at the calculated width and distance, add an `Edge.Cuts` slot if the creepage needs it, place **4-layer Rule Area Keepout** (`tracks + vias + copperpour not_allowed`) across the moat; **Lock** |
| **5** | **Crystals (`XTAL`) & Precision Sensors** (`TMP117/SHT45`, RTD, `VREF`, `4–20 mA`) | Long XTAL traces fail oscillation/EMC; heat-conducting traces ruin `SHT45`/RTD accuracy | Route ultra-short (`2–5 mm`, `0` vias) + stitched GND guard ring + `1.5 mm` thermal relief slots; **Lock** |
| **6** | **Solid Plane Fanout (`In1.Cu`/`In2.Cu`) & Fast Clocks/Buses (`SPI ≥ 10 MHz`, `RMII`, `QSPI`, `SDIO`)** | Autorouting on `In1.Cu` tears the GND return path; autorouting fast clocks causes crosstalk & impedance jumps | Place short manual fanout vias to `In1.Cu`/`In2.Cu` and **Lock**; manually pre-route & **Lock** fast clocks/buses (`SPI ≥ 10 MHz`, `RMII`, `QSPI`, `SDIO`) on `F.Cu` over solid `In1.Cu` GND; **disable `In1.Cu` & `In2.Cu`** in FreeRouting |

---

### 3.3 Critical Specctra `.dsn` Blind Spot & Layer Configuration

**CRITICAL FACT:** Specctra `.dsn` **ONLY exports `Board Setup → Design Rules → Net Classes` and `Rule Areas / Keepouts`**. It **completely ignores `.kicad_dru` custom rules**.

Perform **all 3 safeguards** before every `.dsn` export:
1. **Mirror rules into Net Classes:** Copy every netclass track width, clearance, and via size into `Board Setup → Net Classes`.
2. **Apply `+0.015` to `+0.025 mm` (`+0.02 mm` default) DSN Guard Margin:** Set Netclass clearances in KiCad `+0.02 mm` tighter than `.kicad_dru` floors (e.g., DRU `0.15 mm` → DSN `0.17 mm`; `hole_to_hole ≥ 0.55 mm` for `0.50 mm` DRU) so FreeRouting coordinate rounding never triggers post-SES DRC violations.
3. **Place Explicit 4-Layer Rule Area Keepouts (`F.Cu`, `In1.Cu`, `In2.Cu`, `B.Cu` — `tracks`, `vias`, `copperpour = not_allowed`):** Cover every galvanic/AC/HV isolation moat, RJ45 magnetics core (`ISO_J1_MAGNETICS`), RF antenna keepout, and mounting hole boss `H1..Hn`.

#### Example 4-Layer Net Classes Before `.dsn` Export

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

#### Option B — Headless CLI Flow (Linux)

```bash
# Run in a scratch/tmp directory outside git-tracked production files
PCB="/abs/path/to/pcb/rev-a/<PROJECT>.kicad_pcb"
TMP="/tmp/pcb_fr_$(basename "${PCB%.kicad_pcb}")"
mkdir -p "$TMP"
KPY=python3   # an interpreter that imports pcbnew

# 1. Export Specctra DSN (set KPY to the interpreter from detect_tools.py)
"$KPY" -c "
import pcbnew
b = pcbnew.LoadBoard('$PCB')
assert pcbnew.ExportSpecctraDSN(b, '$TMP/board.dsn'), 'DSN export failed'
"

# 2. Run FreeRouting v2.6.0 headless (or: java -Xmx4g -jar freerouting.jar)
freerouting \
  --gui.enabled=false \
  -de "$TMP/board.dsn" \
  -do "$TMP/board.ses" \
  -mp 100 \
  -mt 4 \
  -is sequential \
  --router.autorouter.ignore_net_classes PLANE_GND,PLANE_PWR

# 3. Import Specctra SES + Refill Zones + Save Board
"$KPY" -c "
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

#### FreeRouting `v2.6.0` Valid CLI Flags & Critical Caveats (checked on 2.6.0)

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

> **FreeRouting `v2.6.0` Caveats:**
> 1. **`-inc` is NOT in `v2.6.0 -h` and is DEPRECATED:** Passing `-inc` emits `WARN The '-inc' command-line flag is deprecated... use '--router.autorouter.ignore_net_classes' instead`. Use `--router.autorouter.ignore_net_classes`, manual plane fanout + lock, layer exclusion via `.rules`, or verify flag behavior before relying on it.
> 2. **NEVER invoke `freerouting --version`:** `--version` is unsupported and causes FreeRouting to load `tutorial_board.dsn` instead of printing a version! Use `freerouting -h` to check version and flags.
> 3. **Do NOT brute-force `-mp 500`:** If **1–5 nets remain unrouted after 100 passes**, stop immediately. Return to KiCad, adjust congested placement or IC rotation, or manually route 2–3 unblocking nets—raising pass count to 500 degrades trace quality and rarely resolves placement congestion.

---

### 3.5 Mandatory 7-Step Post-Routing Hygiene & Cleanup

An imported `.ses` file is **NEVER fabrication-ready** until all 7 checks pass:

1. **Verify `In1.Cu` Solid GND Plane Integrity:** Isolate `In1.Cu` in Layer Manager; confirm **`0`** stray autorouted signal tracks cut across the ground return path.
2. **Verify Isolation Moats & Magnetic/RF Keepouts:** Confirm **`0`** tracks and **`0`** vias encroach on the isolation, mains, magnetics or antenna keepouts of this project.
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
| **Autorouted tracks bridge an isolation barrier** | Specctra `.dsn` ignores `.kicad_dru` custom rules | Add explicit **4-layer Rule Area Keepout** (`tracks`, `vias`, `copperpour = not_allowed`) over the entire moat before `.dsn` export |
| **GND / `3V3` nets snake across `F.Cu`/`B.Cu` or plane `In1.Cu` gets cut** | Plane layers left enabled in FreeRouting, or plane nets not fanned out / ignored | Disable `In1.Cu`/`In2.Cu` in FreeRouting (`F.Cu`/`B.Cu` only), drop short manual fanout vias to planes + lock, and pass `--router.autorouter.ignore_net_classes PLANE_GND,PLANE_PWR` |
| **1–5 pins stay unrouted after 100 passes** | Local placement congestion, bad IC rotation, or dense ratsnest crossing | **Do NOT increase `-mp` to 500.** Return to KiCad, rotate/re-space congested ICs, or manually route 2–3 blocking nets, then re-run |
| **FreeRouting crashes with `OutOfMemoryError` or stalls (>250 parts)** | Default JVM heap too small or too many active layers | Ensure `java -Xmx4g`, activate only `F.Cu`/`B.Cu`, and cap `-mp 100` |
| **KiCad MCP still shows old unrouted tracks after CLI `.ses` import** | MCP holds stale in-memory board state after external `pcbnew` file write | Call `reload_board` in MCP before running any MCP inspection, DRC, or export |
