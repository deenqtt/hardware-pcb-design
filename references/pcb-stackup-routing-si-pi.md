# PCB Stackup, Placement, Routing & SI/PI Standards

> **Calculator:** Run `scripts/pcb_calc.py` (`trace-width`, `via`, `clearance`, `impedance`, `critical-length`) for every quantitative sizing decision. Never hand-wave trace widths, via counts, critical lengths, controlled-Z geometry, or peak-voltage clearances.
> **Cross-References:** For the project ruleset, `.kicad_dru` syntax and the KiCad + FreeRouting workflow, see `kicad10-rules-and-routing.md`.
> **Values here are defaults for ordinary FR-4 boards.** The project profile, the fab capability page and the safety analysis take precedence.

**Contents:** [1. Pre-Layout & Mechanical SSoT](#1-pre-layout--mechanical-ssot) | [2. Return Current Physics & 4L Predicate](#2-return-current-physics--observable-4l-predicate) | [3. 2L, 4L & 6L Stackups & Controlled-Z](#3-2l-4l--6l-stackups--controlled-impedance) | [4. Unified vs. Split GND & 4L Keepouts](#4-unified-solid-gnd-vs-split-gnd--4l-keepout-moats) | [5. Placement, SMPS, Crystal, QFN & Sensors](#5-6-tier-placement-smps-crystal-qfn--thermal-isolation) | [6. Trace/Via Sizing, Critical Length & HS Protocols](#6-trace--via-sizing-critical-length--high-speed-protocols) | [7. HV Clearance, Creepage & Air Slots](#7-high-voltage-clearance-creepage--milled-air-slots) | [8. Copper Pour, Trace Hygiene & Routing Order](#8-copper-pour-trace-hygiene-silkscreen--routing-order)

---

## 1. Pre-Layout & Mechanical SSoT

Before placing a single footprint or drawing a single trace, read and lock every mechanical parameter from `MECHANICAL-CONTRACT.md`:

- **Explicit Coordinate Datum Transform** (KiCad `+Y` downward $\leftrightarrow$ 3D CAD `+Y` upward):
  ```text
  CAD_X = KiCad_X - BOARD_CENTER_X
  CAD_Y = BOARD_CENTER_Y - KiCad_Y
  ```
- **Mandatory `(locked yes)` Elements Before Placement/Routing:**
  1. `Edge.Cuts` outline (dimensions, corner radii/chamfers, isolation milled slots).
  2. All mounting holes (`H1..Hn`) plus standoff/boss keepout radii on both `F.Cu` and `B.Cu`.
  3. Edge connectors (Pin-1 coordinates, rotation, board-edge overhang, left$\leftrightarrow$right pin ordering).
  4. Front-panel UI (LEDs + light-pipe keepouts, buttons, DIP switches + riser allowance, displays).
  5. Z-height envelopes per zone (`F.Cu` center vs. collar/edge, `B.Cu` clearance to enclosure floor ribs — default to **single-sided SMT on `F.Cu`** with trimmed THT leads).
- **Pre-Routing Geometric Gate (Non-Negotiable):** Verify **0 OBB/courtyard overlaps**, 0 edge/mounting/light-pipe keepout violations, and 100% Z-envelope compliance. Save a clean *placed* snapshot before starting routing; never route over colliding footprints.

---

## 2. Return Current Physics & Observable 4L Predicate

Return current follows total loop impedance $Z(\omega) = R + j\omega L$:
- **DC / Low Frequency ($< 10\text{–}100\text{ kHz}$):** Resistive ($R \gg \omega L$) — current spreads along the shortest straight-line path.
- **High Frequency ($> 100\text{ kHz}$ and ALL Digital Edges):** Inductive ($\omega L \gg R$) — return current crowds directly underneath its signal trace to minimize loop inductance.
- **Every Digital Edge is RF:** A 100 kHz GPIO/SPI trace with $t_r = 2\text{ ns}$ has knee frequency $f_{\text{knee}} = 0.35/t_r = 175\text{ MHz}$ (conservative $0.50/t_r = 250\text{ MHz}$).
- **Lateral Return-Current Spread ($h$ = dielectric height above reference plane):**
  $$J(x) = \frac{I}{\pi h} \cdot \frac{1}{1 + (x/h)^2} \implies \mathbf{50\%}\text{ within }\pm h,\quad \mathbf{\sim 80\%}\text{ within }\pm 3h,\quad \mathbf{\sim 90\%}\text{ within }\pm 6h$$
  Any slot, plane split, or dense via-antipad gap beneath a signal trace forces return current to detour, exploding loop area $A$ and radiated EMI ($E \propto f^2 I A$).

### Observable 4-Layer Upgrade Predicate (Zero Nuance Clauses)
Upgrade from 2-layer to **$\ge 4$-layer** if the board contains **ANY** of:
- A switching regulator (buck/boost/flyback) sharing the board with an MCU, RF, or analog section.
- Controlled-impedance interfaces (USB 2.0 HS 90 $\Omega$, Ethernet/HDMI/MIPI/LVDS 100 $\Omega$, RF 50 $\Omega$ $> 25\text{ mm}$).
- Clocks or buses $\ge 10\text{–}20\text{ MHz}$ (SPI, SDIO, QSPI, RMII, DDR), fine-pitch QFN/BGA fanout, or mixed-signal ADC + digital.
- Formal EMC/FCC/CE compliance targets (4-layer cuts radiated EMI by **15–20 dB**).

---

## 3. 2L, 4L & 6L Stackups & Controlled Impedance

### 2-Layer Rules (Only When 4L Predicate Does Not Trigger)
1. Treat `B.Cu` as an unbroken GND plane; route 85–95% of signals & power on `F.Cu`.
2. Keep `B.Cu` jumpers ultra-short ($< 5\text{–}10\text{ mm}$) and never stack them side-by-side into a slot.
3. Zero `B.Cu` traces beneath crystals, SMPS, or fast clocks; flood unused `F.Cu` with stitched GND (zero floating islands).

### 4-Layer Stackup: General Default vs. Dual-GND Option

| Dimension | **General default 4L: `F.Cu / In1.Cu (GND) / In2.Cu (PWR) / B.Cu`** | **EMC/RF Option: `SIG+PWR / GND / GND / SIG+PWR` (Hartley Dual-GND)** |
| :--- | :--- | :--- |
| **Use When** | Most 4L boards (multi-rail distribution, single-sided `F.Cu` SMT, Hybrid FreeRouting on `F.Cu`/`B.Cu`) | Project contract explicitly specifies strict EMC margin (**10–15 dB quieter**), dense two-sided high-speed routing, or pure RF |
| **L1 (`F.Cu`)** | Single-sided SMT, primary & **all high-speed signals**, local regulator thermal pour (higher priority), aux stitched GND pour (`connect_pads no`) | Signals + localized power pours (ref: L2 GND) |
| **L2 (`In1.Cu`)** | **Solid unbroken GND plane** directly beneath `F.Cu` (0 or minimal signals; clean 4L keepout moat only for galvanic isolation) | **Solid unbroken GND plane** |
| **L3 (`In2.Cu`)** | **Solid or split Power plane** per domain (avoid narrow gaps under `B.Cu` fast traces) | **Solid unbroken GND plane** (stitched to L2) |
| **L4 (`B.Cu`)** | Complementary / lower-speed signals + stitched GND pour (avoid bottom SMD when enclosure has floor ribs) | Signals + localized power pours (ref: L3 GND) |
| **L1$\leftrightarrow$L4 Transition Rule** | Keep high-speed/diff-pair/clock/RF on **`F.Cu`**! If a fast edge MUST transition `L1↔L4`, place a **`10–100 nF` stitching decoupling cap** bridging `In1.Cu`–`In2.Cu` immediately adjacent to the via | Place a **GND stitching via within 1–2 mm** of every `L1↔L4` transition via (`G-P-N-G` symmetric flanking vias for diff pairs) |
| **Interplane $C$** | Thick 1.06–1.20 mm L2–L3 core gives ~3.4–3.8 pF/cm² (rely on discrete local decoupling) | Local outer power pours over thin 0.10–0.21 mm prepreg give **18–36 pF/cm²** (5–12$\times$ higher) |

### 6-Layer Stackups & Heavy-Copper / High-Tg Construction
- **Standard High-Speed Stripline:** `SIG / GND / SIG / SIG / GND / SIG` — route L3 & L4 orthogonally (H vs. V) to prevent broadside crosstalk; local power pours on L1/L6 or L3/L4.
- **Classic Mixed Power:** `SIG / GND / SIG / PWR / GND / SIG` — keep L3 closer to L2 GND than L4 PWR; no high-speed routing on L4.
- **Ultra-EMC (Hartley):** `SIG+PWR / GND / SIG+PWR / GND / SIG+PWR / GND` — every signal layer adjacent to solid GND.
- **Heavy-Cu & High-Tg (Drives, Inverters, High-Current Modules):** Specify **`2–4 oz` Cu** and **High-Tg FR-4 ($\text{Tg} \ge 170^\circ\text{C}$)** for high-current power stages and elevated-ambient industrial assemblies (enforce fab minimums: $\ge 0.20\text{ mm}$ trace/space on 2 oz Cu).

### Controlled-Impedance Stackups (example fab: JLCPCB)
Use the stackup table of the fab you order from. The rows below show how much the prepreg changes the widths. Standard 1.6 mm FR-4 ENIG (1 oz outer / 0.5 oz inner Cu, solder mask $\varepsilon_r \approx 3.8$). **Always put the exact stackup ID on the fab order**. `7628` and `3313` differ by **$2\times$ prepreg thickness**:

| Stackup ID | Outer Prepreg $H$ | Prepreg $\varepsilon_r$ | 50 $\Omega$ SE ($W$) | 90 $\Omega$ Diff ($W / S$) | 100 $\Omega$ Diff ($W / S$) | Best For |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`JLC04161H-7628`** | **0.2104 mm** (8.3 mil) | 4.4 | **0.35 mm** (13.8 mil) | **0.25 / 0.24 mm** (9.7 / 9.5 mil) | **0.18 / 0.18 mm** (7.2 / 7.0 mil) | Robust wider traces, 50 $\Omega$ RF feeds, free-tier 4L default |
| **`JLC04161H-3313`** | **0.0994 mm** (3.9 mil) | 4.1 | **0.18–0.19 mm** (7.2 mil) | **0.13–0.14 / 0.13–0.15 mm** (5.2 / 5.5 mil) | **0.10–0.11 / 0.15–0.18 mm** (4.0 / 6.5 mil) | Fine-pitch QFN/BGA, narrow diff pairs, tightest coupling to GND |
| **`JLC06161H-3313`** | **0.0994 mm** (3.9 mil) | 4.1 | **0.18–0.19 mm** | **0.13–0.14 / 0.13–0.15 mm** | **0.10–0.11 / 0.15–0.18 mm** | Dense 6L SoC/FPGA/multi-rail boards |

Verify custom `W`/`S`/`h`/`er` with `scripts/pcb_calc.py impedance` and lock final widths against the fab's 2D field solver ($\pm 10\%$ std tolerance).

---

## 4. Unified Solid GND vs. Split GND & 4L Keepout Moats

**Default Rule (99% of Mixed-Signal Boards):** Use **ONE unified, unbroken GND plane** (`In1.Cu`) + strict **physical zone partitioning** (Henry W. Ott).
- **Why Arbitrary `AGND`/`DGND`/`PGND` Splits Fail:** HF return currents stay within $\pm 3h$ beneath their own traces and will NOT invade the analog zone when digital/SMPS routing is quarantined. Cutting `In1.Cu` turns the PCB into a **slot/dipole antenna** and forces crossing traces to detour across thin bridges, injecting $L \cdot di/dt$ ground bounce (on a 16-bit 2.5 V ADC, $1\text{ LSB} = 38.1\ \mu\text{V}$).
- **Correct Spatial Partitioning:**
  1. Divide into clean physical zones: **Power/SMPS** | **Digital/MCU + High-Speed I/O** | **Quiet Analog/ADC** (opposite corner from SMPS).
  2. Straddle the ADC across the analog/digital boundary; tie both `AGND` and `DGND` directly to unified GND.
  3. Zero digital/SMPS traces inside the analog zone on **ANY** layer.
  4. **Split Power Rails, NOT Ground:** Feed `AVDD` through a damped ferrite bead or dedicated quiet LDO at the analog zone boundary.

### Permitted Plane Splits & Keepout Moats on All Layers
Place explicit **4-layer Rule Area Keepouts** (`F.Cu`, `In1.Cu`, `In2.Cu`, `B.Cu`: `tracks`, `vias`, `copperpour` = *not allowed*) for:
1. **Galvanic Safety Isolation:** Under DC-DC and digital isolators (typically `2.4–4.0 mm` for 2–2.5 kVDC parts), AC mains (often $\ge 6.4\text{ mm}$ reinforced), drives of 380–750 V (often $\ge 8.0\text{ mm}$), with a slot where creepage needs it; the safety analysis sets the real width), PoE, and isolated RS-485/CAN — **ZERO signal traces cross the barrier** (bridged ONLY by safety-rated isolators, optocouplers, transformers, or Y-caps).
2. **Magnetics & RF Keepouts:** Clear all copper/pours/traces beneath RJ45 MagJack transformer cores (`ISO_J1_MAGNETICS`), unshielded inductors (per datasheet), and PCB/chip/module RF antennas (**$\ge 15\text{ mm}$** typical clearance on ALL layers, zero copper/silk/parts).
3. **$\ge 20$-bit Low-Frequency DC Instrumentation ($\text{nV–}\mu\text{V}$):** Permitted ONLY if spatial partitioning cannot keep heavy DC return currents ($I \cdot R_{\text{plane}}$) away from the ADC; join planes at a **single bridge directly under the ADC** and route **100% of crossing traces over that bridge**.

---

## 5. 6-Tier Placement, SMPS, Crystal, QFN & Thermal Isolation

### 6-Tier Placement Hierarchy (Strict Order Before Routing)
1. **Tier 1 — Mechanical & I/O Boundary:** `Edge.Cuts`, `H1..Hn`, external connectors, buttons, LEDs, DIP switches, enclosure keepouts — all `(locked yes)`.
2. **Tier 2 — Power Entry, Surge Protection & SMPS:** Place protection chain (`Pin → Fuse/PTC → TVS [SMCJ/SM712/USBLC6/PESD] → CMC → IC`) right behind connector pins for **strict flow-through routing** (trace MUST pass through TVS pad first, zero T-stubs); quarantine SMPS away from analog/RF.
3. **Tier 3 — Core MCU/SoC & Crystal:** Orient main ICs (MCU/PHY/AFE/transceiver) for minimum ratsnest crossing; lock crystal + C0G load caps `2–5 mm` from `OSC_IN`/`OSC_OUT`.
4. **Tier 4 — High-Speed I/O & ESD:** Place ESD arrays directly at connector pins (`Connector → ESD → CMC → IC`, flow-through, zero stubs).
5. **Tier 5 — Sensitive Analog & Precision Sensors:** Quietest corner opposite heat sources (buck, LDO, Ethernet PHY, high-current drivers); compact Vref/op-amp/anti-aliasing front-end.
6. **Tier 6 — Decoupling & Support Passives:** Smallest bypass cap (`100 nF`, 0402/0603) closest to each `VDD`/`VSS` pair on the same layer; series termination resistors (`22–33 Ω`) right at the **driver pin**.

### SMPS (Buck / Boost) Critical Layout
1. **Hot Loop FIRST (Highest Priority on Board):**
   - **Buck:** Ceramic $C_{IN} \to \text{VIN} \to \text{HS FET} \to \text{SW} \to \text{LS FET/Diode} \to \text{PGND} \to C_{IN}\text{ GND}$.
   - **Boost:** Switch ($\text{SW–PGND}$) $\to$ Sync FET/Diode ($\text{SW–VOUT}$) $\to$ Ceramic $C_{OUT}$ ($\text{VOUT–PGND}$) $\to$ Switch $\text{PGND}$.
   - **Rules:** High-frequency ceramic $C_{IN}$ (buck) / $C_{OUT}$ (boost) on **same layer**, immediately across IC power/`PGND` pins. **ZERO vias** inside primary hot loop. Target perimeter **$< 5\text{–}10\text{ mm}$** (area $< 10\text{ mm}^2$).
2. **Compact `SW` Node:** Short, compact `F.Cu` polygon directly from IC `SW` pin to inductor pad — no excess copper flood, no unnecessary vias. Place $C_{\text{BOOT}}$ tight across `BOOT`–`SW`.
3. **Feedback (`FB`) & Kelvin Sense:** Place `FB` divider directly beside IC `FB` pin (`< 3–5 mm`). Route sense trace from **`C_OUT` positive pad** (NEVER inductor pad!), far from `SW`/`BOOT`/inductor.
4. **Inductors:** Use **shielded** inductors; zero sensitive traces (`FB`, `COMP`, analog, crystal) under or beside the inductor.
5. **Local `PGND`/`AGND` Tie:** Group $C_{IN}$, $C_{OUT}$, and IC `PGND`/EPAD tightly on L1 with dense GND via array to L2. Tie quiet control `AGND` (`FB` bottom, `COMP`, `SS`) to IC `AGND` pin and join `PGND` at one quiet point (EPAD or $C_{OUT}$ GND).
6. **Regulator `TAB` Net Trap:** Always verify the electrical net of every regulator/LDO exposed tab before creating thermal pours or vias (e.g. `1117` LDO **`TAB = VOUT`, NOT `GND`**).

### Crystal Oscillator Layout (ST AN2867)
- Place within **`2–5 mm`** of MCU `OSC_IN`/`OSC_OUT`; ultra-short, straight, symmetric traces; **zero vias** on crystal lines.
- Place C0G/NP0 load caps directly at crystal pads, grounded straight to nearest MCU `VSS` / L2 GND.
- **Solid L2 GND directly underneath** — zero other traces on ANY layer beneath the crystal.
- Top-layer **grounded guard ring** surrounding crystal + load caps + traces, stitched with multiple vias to L2 GND. Keep SMPS/USB/high-speed clocks **$\ge 5\text{–}10\text{ mm}$** away.

### QFN / PowerPAD Thermal Vias (TI SLMA002 / SLMA004) & Sensor Thermal Slots
- **Thermal Via Geometry:** **`0.30 mm`** finished drill ($\le 0.33\text{ mm}$ max untented to prevent solder wicking) on a **`0.8–1.2 mm` pitch grid** across the exposed pad (~50–70 °C/W per via $\implies 9$ vias $\approx 6\text{–}8^\circ\text{C/W}$; e.g. 4$\times$ VIPPO under QFN PHY).
- **Solder Wicking Prevention:** Best = **VIPPO** (resin-plugged & copper-capped, IPC-4761 Type VII, low/zero surcharge on 4L+/6L+ at JLCPCB). Budget 2L = top-side solder mask tenting/dam ($\ge 0.10\text{ mm}$ overlap) OR $\le 0.30\text{ mm}$ drill + segmented 50–70% paste stencil. **NEVER bottom-side-only tent open thermal vias** (trapped flux outgasses and blows huge solder voids).
- **Copper Spreading:** $1\text{ in}^2$ of 1 oz Cu gives $\theta_{JA} \approx 45\text{–}60^\circ\text{C/W}$ (diminishing returns past $2\text{ in}^2$ on 1 oz — stitch multi-layer planes or upgrade to 2 oz).
- **Precision Sensor Thermal Relief Slot:** Isolate precision temperature/humidity sensors (`TMP117`, `SHT45`, RTD AFE) from board heat with a **`1.5 mm` milled thermal relief slot** (`Edge.Cuts`) around the sensor peninsula, bridged only by minimal narrow traces (no ground/power pour conducting heat into the sensor island).

---

## 6. Trace & Via Sizing, Critical Length & High-Speed Protocols

### Starting Widths (1 oz)
| Trace Class | Standard Width | Notes |
| :--- | :--- | :--- |
| General digital signals | `>= 0.15 mm` (min `0.135 mm` ONLY in tight LQFP/QFN pin gaps) | Clearance min `0.15 mm` |
| Differential pairs (GbE / USB / RS-485) | Per stackup $Z_{\text{diff}}$ (`~0.18 mm` 100 $\Omega$ std 4L; `0.20–0.25 mm` RS-485) | Parallel, phase-matched, over unbroken reference plane |
| Upstream surge nets (`*_EXT`, connector to TVS) | **`0.25–0.30 mm`** | **NEVER** use `0.15 mm` traces to carry surge current |
| Sensitive analog rails (`VDDA`, `AVETH`, `VREF`) | `0.20–0.25 mm` | Isolate from fast-switching digital nets |
| ESD / Shield drain | **`>= 0.50 mm`** | Short & wide to HV cap / bleeder / PE |
| Primary power (`VIN`, `5V`, `SW`, `PGND`) | `0.45–1.10 mm` (`>= 1.0 mm` or copper pour for `> 2 A`) | Verify ampacity & IR drop via `pcb_calc.py trace-width` |
| Standard 4L non-microvia | `0.45–0.60 mm` OD / `0.25–0.30 mm` drill | `hole_to_hole >= 0.45–0.50 mm` (no microvia surcharge) |

### Trace Ampacity (IPC-2221 / IPC-2152) & DC IR Drop (`pcb_calc.py trace-width`)
$$A_{\text{mil}^2} = \left(\frac{I}{k \cdot \Delta T^{0.44}}\right)^{1/0.725}, \qquad W_{\text{mil}} = \frac{A_{\text{mil}^2}}{t_{\text{mil}}} \qquad (k_{\text{ext}} = 0.048,\ k_{\text{int}} = 0.024)$$
Copper thickness: `0.5 oz` = 17.5 µm (0.69 mil), `1 oz` = 35 µm (1.38 mil), `2 oz` = 70 µm (2.76 mil).

| Current ($I$) | Ext 1 oz, $\Delta T=10^\circ\text{C}$ | Int 1 oz, $\Delta T=10^\circ\text{C}$ | Ext 2 oz, $\Delta T=10^\circ\text{C}$ | Ext 1 oz, $\Delta T=20^\circ\text{C}$ |
| :--- | :--- | :--- | :--- | :--- |
| **0.5 A** | 0.12 mm* | 0.30 mm | 0.06 mm* | 0.08 mm* |
| **1.0 A** | 0.30 mm | 0.78 mm | 0.15 mm* | 0.20 mm |
| **2.0 A** | 0.78 mm | 2.03 mm | 0.39 mm | 0.51 mm |
| **3.0 A** | **1.37 mm** | 3.56 mm | 0.68 mm | **0.90 mm** |
| **5.0 A** | 2.77 mm | 7.19 mm | 1.38 mm | 1.82 mm |
| **10.0 A** | 7.19 mm | 18.72 mm | 3.60 mm | 4.72 mm |

*\*Enforce fab minimum ($\ge 0.15\text{ mm}$ for 1 oz; $\ge 0.20\text{ mm}$ for 2 oz).*
- **IPC-2152 & IR Drop:** IPC-2221 over-penalizes internal traces by $2.6\times$; routing within $\le 0.5\text{ mm}$ of a solid plane boosts ampacity ~40%. For low-voltage rails, **DC drop often governs**: 1 oz Cu sheet resistance is **$R_\square \approx 0.49\text{ m}\Omega/\square$** at 25 °C ($0.57\text{ m}\Omega/\square$ at 65 °C). Verify **$\Delta V \le 2\text{–}3\%$** of rail voltage via `pcb_calc.py trace-width -l <mm>`.

### Via Ampacity, Inductance & $\lambda/20$ Stitching (`pcb_calc.py via`)
| Finished Drill ($D$) | Barrel Area (25 µm plating) | Est. Max ($\Delta T=10^\circ\text{C}$) | Est. Max ($\Delta T=20^\circ\text{C}$) | Derated Design Budget |
| :--- | :--- | :--- | :--- | :--- |
| **0.20 mm** (7.9 mil) | 0.0137 mm² | ~1.05 A | ~1.40 A | $\le 0.75\text{ A/via}$ |
| **0.30 mm** (11.8 mil) | 0.0216 mm² | ~1.45 A | ~1.95 A | **$\le 1.00\text{ A/via}$** |
| **0.40 mm** (15.7 mil) | 0.0294 mm² | ~1.80 A | ~2.45 A | $\le 1.30\text{ A/via}$ |
| **0.50 mm** (19.7 mil) | 0.0373 mm² | ~2.15 A | ~2.90 A | $\le 1.60\text{ A/via}$ |

- **Parallel Power Vias:** $N_{\text{vias}} = \lceil I_{\max} / I_{\text{via,derated}} \rceil + 1$ redundant via.
- **Via Inductance (Bogatin):** $L_{\text{via}} \approx 5.08 \cdot h_{\text{in}} [\ln(4 h_{\text{in}} / d_{\text{in}}) + 1]\text{ nH}$. Full 1.6 mm board (`0.3 mm` drill) $\approx \mathbf{1.30\text{ nH}}$ vs. short `L1→L2` decoupling via ($h = 0.21\text{ mm}$) $\approx \mathbf{0.10\text{ nH}}$ (dual parallel vias on cap pads halve mounting inductance).
- **Ground Stitching Spacing ($\lambda/20$, FR-4 $\varepsilon_r = 4.4 \Rightarrow v_p \approx 1.43 \times 10^8\text{ m/s}$):**

| Edge Rise Time ($t_r$) | $f_{\text{knee}} = 0.35/t_r$ | Max Spacing ($\lambda/20$) | Conservative ($0.50/t_r$) | Conservative Spacing |
| :--- | :--- | :--- | :--- | :--- |
| **5.0 ns** (Slow GPIO / I²C) | 70 MHz | 102 mm | 100 MHz | 71.5 mm |
| **2.0 ns** (MCU / SPI) | 175 MHz | 40.9 mm | 250 MHz | 28.6 mm |
| **1.0 ns** (Fast SPI / USB FS) | 350 MHz | 20.4 mm | 500 MHz | 14.3 mm |
| **0.5 ns** (USB HS / Fast SoC) | 700 MHz | 10.2 mm | 1.0 GHz | 7.2 mm |
| **0.2 ns** (DDR / USB3 / 2.4 GHz) | 1.75 GHz | 4.1 mm | 2.5 GHz | 2.9 mm |

- **Mandatory Transition Return Path:** Differential pairs changing layers require **two symmetric flanking GND vias (`G-P-N-G`)** on dual-GND stackups (or adjacent `10–100 nF` L2–L3 stitching cap on `Sig/GND/PWR/Sig`).

### Critical Trace Length & Protocol Impedance / Skew Table (`pcb_calc.py critical-length`)
A trace acts as a transmission line (needing controlled-Z and/or `22–33 Ω` series source termination at the driver) when length exceeds $l_{\text{crit}} = v_p \cdot t_r / 6$ (conservative Bogatin; $v_p \cdot t_r / 4$ relaxed). For FR-4 outer microstrip ($v_p \approx 163\text{ mm/ns}$): $t_r = 1.0\text{ ns} \Rightarrow \mathbf{27\text{ mm}}$, $1.5\text{ ns} \Rightarrow \mathbf{41\text{ mm}}$, $2.0\text{ ns} \Rightarrow \mathbf{54\text{ mm}}$.

| Protocol | Target $Z$ | Intra-Pair Skew ($+$ vs. $-$) | Inter-Pair / Bus Match | Key Routing Rules |
| :--- | :--- | :--- | :--- | :--- |
| **USB 2.0 FS** (12 Mbps) | $90\ \Omega \pm 15\%$ | $\le 2.5\text{ mm}$ | N/A | Solid GND ref, zero stubs |
| **USB 2.0 HS** (480 Mbps) | **$90\ \Omega \pm 10\%$** | **$\le 0.15\text{–}0.25\text{ mm}$** | N/A | Prefer 100% `F.Cu` over solid `In1.Cu`; flow-through ESD ($< 1\text{ pF}$) at connector; $\ge 5\text{–}10\text{ mm}$ from SMPS |
| **USB 3.x** (5–10 Gbps) | **$90\ \Omega \pm 10\%$** | **$\le 0.125\text{ mm}$** | Independent | Symmetric 100 nF AC caps on TX; max 2 vias w/ `G-P-N-G` + anti-pad void |
| **Ethernet 100/1000** | **$100\ \Omega \pm 10\%$** | **$\le 0.125\text{ mm}$** | $\le 1.25\text{–}2.5\text{ mm}$ | 1.5 kV isolation moat under magnetics (`ISO_J1_MAGNETICS`) |
| **HDMI / MIPI / LVDS** | **$100\ \Omega \pm 10\%$** | **$\le 0.05\text{–}0.125\text{ mm}$** | $\le 0.25\text{–}1.25\text{ mm}$ | $3H\text{–}5H$ spacing between pairs; flow-through ESD |
| **RS-485 / CAN-FD** | **$120\ \Omega \pm 10\%$** | $\le 2.5\text{–}5\text{ mm}$ | N/A | Keep PCB stub $< 10\text{–}25\text{ mm}$ |
| **RF / Wi-Fi / BLE / Clock** | **$50\ \Omega \pm 5\text{–}10\%$** | N/A | N/A | Microstrip or CPWG over solid GND; via fence $\le \lambda/20$ (~2–3 mm @ 2.4 GHz); $\pi$-matching network at antenna |

- **Crosstalk & Skew Geometry:** Edge-to-edge gap **$S \ge 3H$** ($< 2\text{–}3\%$ crosstalk) or **$S \ge 5H$** ($< 1\%$ for clocks, `SCLK`, reset, sensitive analog; `3W`/`5W` center-to-center quick check). Match intra-pair skew **immediately at the bend/pad asymmetry**. Zero T-stubs on high-speed lines or ESD taps.

---

## 7. High-Voltage Clearance, Creepage & Milled Air Slots

### IPC-2221B Table 6-1 Minimum Clearance (`pcb_calc.py clearance`)
**CRITICAL RULE:** Always size for **MAXIMUM PEAK VOLTAGE** — including AC $\sqrt{2}$ peak **AND TVS clamping / hot-plug transient voltage $V_C$**! (Example: a 24 V rail protected by `SMBJ28CA`/`SMBJ30CA` clamps at **45–48 V peak** $\implies$ `31–50 V` row where `B2` external uncoated jumps from `0.10 mm` to **`0.60 mm`**.)

| Peak Voltage (DC, Peak AC, or TVS $V_C$) | B1: Internal | B2: External Uncoated ($\le 3050\text{ m}$) | B4: External w/ Solder Mask |
| :--- | :--- | :--- | :--- |
| **0 – 15 V** | 0.05 mm | 0.10 mm | 0.05 mm |
| **16 – 30 V** | 0.05 mm | 0.10 mm | 0.05 mm |
| **31 – 50 V** *(incl. 24 V w/ TVS!)* | 0.10 mm | **0.60 mm** | 0.13 mm |
| **51 – 100 V** | 0.10 mm | 0.60 mm | 0.13 mm |
| **101 – 150 V** | 0.20 mm | 0.60 mm | 0.40 mm |
| **151 – 300 V** | 0.20 mm | 1.25 mm | 0.40 mm |
| **301 – 500 V** *(incl. 230 V AC = 325 V pk)* | 0.25 mm | 2.50 mm | 0.80 mm |
| **Above 500 V** | $0.25 + 0.0025(V-500)$ | $2.50 + 0.0050(V-500)$ | $0.80 + 0.00305(V-500)$ |

### Regulatory Product Safety (IEC 62368-1 / IEC 60664-1 — Supersedes IPC-2221 for Mains!)
For **230 V AC Mains** (250 V RMS, Pollution Degree 2, OVC II, 2.5 kV impulse, FR-4 Material Group IIIa):
- **Functional (L–N after fuse):** Clearance $\ge 1.5\text{ mm}$ | Creepage $\ge 2.5\text{ mm}$ (target $\ge 3.0\text{ mm}$).
- **Basic (Mains to PE):** Clearance $\ge 1.5\text{ mm}$ | Creepage $\ge 2.5\text{–}3.2\text{ mm}$ (target $\ge 3.2\text{ mm}$).
- **Reinforced (Mains to SELV/USB):** Clearance $\ge 3.0\text{ mm}$ | Creepage $\ge 5.0\text{–}6.4\text{ mm}$ (target **$\ge 6.4\text{–}8.0\text{ mm}$**).
- **Milled Air Slots:** Increase **creepage ONLY** (air still arcs across straight-line clearance!). Min slot width: PD1 $\ge 0.25\text{ mm}$, **PD2 $\ge 1.0\text{ mm}$** (recommend **`1.5–2.0 mm`** for clean CNC milling; `2.0–3.0 mm` for AC mains / HV drives), PD3 $\ge 1.5\text{ mm}$. Keep copper and silkscreen **$\ge 0.5\text{ mm}$** from slot edges.

---

## 8. Copper Pour, Trace Hygiene, Silkscreen & Routing Order

### Copper Pour & Zone Hygiene
- **Auxiliary Outer Ground Pours (`F.Cu` / `B.Cu`):**
  - `clearance >= 0.35 mm`, `min_thickness >= 0.25 mm`.
  - **`island_removal_mode 0` (*Remove islands: Always*)** — zero floating copper slivers / passive EMI radiators.
  - **`connect_pads no` on `F.Cu` auxiliary GND pour** — prevents SMD tombstoning and starved thermal joints (SMD pads connect via short trace/fanout via to `In1.Cu`; regulator local thermal pours carry higher zone priority).
- **Direct Connect vs. Thermal Reliefs:**
  - **Direct solid connect (NO reliefs):** Thermal vias and high-current power/GND plane vias.
  - **Thermal relief spokes (4 spokes, `0.25–0.50 mm`):** THT pads and plane/power-pour connections to small 2-pin passives.
- **Board Edge Pullback:** **$\ge 0.40\text{ mm}$** is a safe default for routed edges (`Track` & `Zone`; $\ge 0.50\text{ mm}$ for V-score panels; $\ge 1.0\text{ mm}$ for HV). Recess `In2.Cu` PWR planes `0.5–1.0 mm` further inward than GND planes.
- **Via Stitching:** Scatter `0.50/0.25 mm` or `0.60/0.30 mm` vias around the board perimeter and open areas tying `F.Cu ↔ In1.Cu ↔ B.Cu` per GND domain (spaced $\le \lambda/20$, respecting all isolation keepouts).
- **Filled Zone Commit Law:** Always refill zones (`ZONE_FILLER` / `kicad-cli pcb drc --refill-zones --save-board`) and save all zones **filled** before commit or Gerber export.

### Trace & Silkscreen Hygiene
- **45° Miters / Arcs ONLY:** Zero `90°` corners mid-trace; **0** duplicate/overlapping segments; **0** acute angles (`< 85°` / acid traps).
- **Clean Geometry:** Remove micro-wiggles ($\le 0.15\text{–}0.16\text{ mm}$), dangling track/via stubs, and merge collinear segments.
- **Silkscreen & Branding:** Show **every** refdes, including dense 0402/0603 (rules and tool: `placement-optimization.md` section 6); keep IC, connector, LED, switch, jumper, and polarity (`+`, Pin-1 dot) clear outside component bodies. Draw company logo on `F.SilkS` as vectors (`gr_poly` + `gr_rect`, line $\ge 0.15\text{ mm}$) with **Product Code + PCB Revision**. Target **`0` silkscreen warnings** (except approved overhang connectors).

### Routing Order
1. **Stackup, Locked Mechanics, Unified GND, 4L Keepouts & Net Classes** (`kicad10-rules-and-routing.md`).
2. **Manual + Lock:** SMPS hot loops, `SW` polygon, Kelvin `FB`, upstream TVS/ESD flow-through, AC mains / HV / isolation barriers.
3. **Manual + Lock:** Sensitive analog front-end, `VREF`, ADC, precision temp sensors (with `1.5 mm` thermal slots), crystals (with guard ring).
4. **Manual + Lock:** High-speed diff pairs (`90/100/120 Ω`), RF `50 Ω CPWG` + via fence, fast clocks & buses (`SPI >= 10 MHz`, `SDIO`, `QSPI`, `RMII`, `3H–5H` spacing, source series resistors).
5. **Decoupling, Main Power Pours & Plane Fanout Vias** (`GND`/`PWR` short vias to `In1.Cu`/`In2.Cu`).
6. **General Digital Signals:** Route manually OR via **Hybrid KiCad 10 + FreeRouting** (`F.Cu`/`B.Cu` only, `In1.Cu`/`In2.Cu` disabled, `+0.02 mm` DSN guard margin, 4L keepouts — see `references/kicad10-rules-and-routing.md`).
7. **Post-Routing Cleanup:** Trace hygiene (`45°`, 0 stubs/acid traps) $\to$ GND stitching vias $\to$ refill & save zones filled $\to$ Hard Gate 3 `kicad-cli pcb drc` (`references/kicad10-rules-and-routing.md`).
