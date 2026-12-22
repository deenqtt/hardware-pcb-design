# Schematic Design, Components, GSPE Standards & Protection

> Use `scripts/pcb_calc.py` (`power`, `crystal`, `i2c`, `clearance`, `critical-length`) for all quantitative sizing—never guess values under schedule pressure. Cross-reference `references/pcb-stackup-routing-si-pi.md` for PCB clearance/stackup and `references/kicad10-presets-and-freerouting.md` for `.kicad_dru` rules.

**Contents:** [1. KiCad 10 Real-Wired Standard & Gate 1](#1-kicad-10-real-wired-standard--gate-1) | [2. GSPE Input Protection & Principal Engineer Rules](#2-gspe-input-protection--principal-engineer-rules) | [3. Power Architecture, UVLO & MLCC/Bead Physics](#3-power-architecture-uvlo--mlccbead-physics) | [4. MCUs, Crystals & Platform Checklists](#4-mcus-crystals--platform-checklists) | [5. Interfaces, PoE+ & Inductive Loads](#5-interfaces-poe--inductive-loads) | [6. Derating, BOM Hygiene & GSPE Master BOM](#6-derating-bom-hygiene--gspe-master-bom) | [7. EMC, AC Mains, HV Drive, RF 50Ω & SIL-3 STO](#7-emc-ac-mains-hv-drive-rf-50ω--sil-3-sto)

---

## 1. KiCad 10 Real-Wired Standard & Gate 1

### Hierarchical Sheet Architecture (Lowercase Domain Sheets)
For any multi-IC or industrial board, split into a thin root sheet plus lowercase functional child sheets:
- **`<PROJECT>.kicad_sch` (Root):** Sheet block index, connector/netclass map, Power Tree table (rail, source, $I_{\max}$, worst-case $P_D$), revision/stackup notes, and official title block. Never dump detailed circuitry onto the root sheet.
- **`01_power.kicad_sch`:** Input protection chain, EMI filters, primary/secondary regulators, isolated DC-DC, $V_{\text{ref}}$, power-fail NMI, and **all `PWR_FLAG` symbols**.
- **`02_mcu_core.kicad_sch`:** MCU/SoC/DSP/FPGA, crystals/oscillators, external watchdog + reset supervisor, boot strapping, per-pin `VDD`/`VDDA`/`VCAP` decoupling, FRAM/Flash/Crypto, SWD/JTAG debug header.
- **`03_comm.kicad_sch`:** Ethernet PHY/Switch/MagJack, EtherCAT, RS-485/CAN, USB-C, Cellular/Wi-Fi/Zigbee/RFID + edge ESD/surge protection.
- **`04_isolation.kicad_sch`:** Digital isolators (`ISO77xxF`), optocouplers, address decoders/muxes, series damping, deterministic fail-safe pulls.
- **`05_ui_indicators.kicad_sch`:** Status/channel LEDs, light-bar, DIP/tactile switches, buzzer, display connector.
- **`06_io_channels.kicad_sch`** *(split upper/lower if high channel count)*: Field terminal blocks, per-pin TVS/PTC, analog AFE/filters, DI/DO/relay/gate-driver stages.

### Real-Wired Drafting & Naming Discipline (HARD LAW)
- **Zero Net-Label-Only Soup:** Components inside a functional block (protection chain, feedback divider, RC filter, decoupling, crystal, transistor/opto, pulls) **MUST** connect with orthogonal physical wires + explicit junctions on a strict **`1.27 mm` (`50 mil`) or `2.54 mm` grid**. KiCad 10 GSPE presets enforce `isolated_pin_label = error` to reject net-label soup automatically.
- **Wiring Density Metrics:** **`junctions > 0`** and **`wires / (local_labels + global_labels) >= 1.8`** (benchmark `GSPE-6015 Rev F`: 936 wires, 266 junctions, ratio 3.87).
- **Flow & Geometry:** Positive rails point UP, GND points DOWN; signals flow **left → right** (input/protection → IC → output/filter); power flows **top → bottom**; **ZERO 4-way wire junctions** (stagger into two 3-way T-junctions); group blocks in numbered frames (`01`, `02`, ...) with inline engineering formulas (UVLO, divider math, DNP bring-up notes).
- **Official Power Symbols Only:** Always use KiCad power symbols (`+24V_IN`, `+5V0_MAIN`, `+3V3_DIG`, `+3V3_ANA`, `+5V_ISO`, `GND`/`PGND`/`AGND`, `GND_ISO`, `PE_CHASSIS`), never plain net labels for supply rails. Avoid vague `VCC`/`VDD` on multi-rail boards. Never split the primary board GND plane (`PGND`/`AGND` net-tie locally only; `GND_ISO` is strictly galvanically isolated).
- **Pre/Post-Protection Net Separation:** Name nets cleanly across protection stages (`VIN` → `VIN_FUSED` → `VIN_CMC` → `VIN_OK`; `CH0_EXT` → `CH0_PROT`) so KiCad `NetClass` and `.kicad_dru` surge/isolation rules match automatically.
- **Differential & Active-Low Conventions:** Consistent `_P`/`_N` pairs (`USB_D_P`/`USB_D_N`, `ETH_TX0_P`/`ETH_TX0_N`, `RS485_A`/`RS485_B`, `CAN_H`/`CAN_L`) and tilde-brace active-low syntax (`~{RESET}`, `~{CS}`, `~{OE}`).
- **`global_label` / `hierarchical_label`:** Reserved strictly for inter-sheet signals (`SPI`, `I2C`, `UART`, `RMII`, `CHx`) or long-span cross-sheet buses.

### Two-Mode KiCad 10 Generation & Local Library Portability
1. **Mode A — Programmatic S-Expression Builder (Greenfield):** Read stock symbols from KiCad 10 system libraries (`share/kicad/symbols/*.kicad_sym`), **flatten `(extends "...")` inheritance** into embedded `(lib_symbols ...)` so the schematic is 100% self-contained in KiCad 10, compute rotated/mirrored pin coordinates mathematically, and emit wires/junctions/labels/power/`no_connect` strictly on the `1.27 mm`/`2.54 mm` grid (zero off-grid pins).
2. **Mode B — Surgical Editing + `${KIPRJMOD}` Lock (Iterations):** Store custom symbols/footprints locally (`<LIB>.kicad_sym`, `<LIB>.pretty/`) and reference **all** `sym-lib-table` / `fp-lib-table` paths via `${KIPRJMOD}/...` (zero absolute paths).

### Mandatory Symbol Properties & Locked Design `BOM.csv`
Populate from schematic capture: `Reference`, `Value`, `Footprint`, `Datasheet`, `DNP` (if unpopulated), `MPN`, `LCSC`, and **`BOM_Note`** (locks dielectric/package/bring-up constraints, e.g., `"1206 C0G 50V — NO X7R substitution"` or `"0R DNP during SWD bring-up"`). Export locked design `pcb/rev-x/BOM.csv` with columns: `Refs, Value, Footprint, Qty, Status (FIT/DNP), MPN, LCSC, BOM_Note`.

### KiCad 10 ERC Traps & Gate 1 CLI Verification (LOCKED)

| ERC Failure | Root Cause | Mandatory Fix |
| :--- | :--- | :--- |
| `Input Power pin not driven by Output Power` | Power passes through `Passive` pins (connectors, fuses, beads, diodes, inductors, FETs) or `GND` lacks driver. | Place **`PWR_FLAG`** on `GND`/`GND_ISO` and every rail downstream of passive series parts. |
| `Output Power connected to Output Power` | Two `power_out` pins or duplicate `PWR_FLAG` on one net. | Remove duplicate `PWR_FLAG` or isolate rails via OR-ing diodes / ideal-diode controller. |
| `Pin not connected` / single-node net | Bare unused GPIO or `NC` pin. | Verify datasheet (float vs tie-GND) and place explicit **`no_connect` (`X`)**. |
| `isolated_pin_label` / off-grid wire | Label placed directly on pin stub or off `1.27 mm` grid. | Replace label-soup with physical wires on `1.27 mm` grid. |

**Gate 1 Exit Commands (`0` Errors, `0` Warnings, `0` Exclusions, `0` Single-Node Nets):**
```bash
kicad-cli sch erc --severity-all --exit-code-violations --format json -o out/rev-<x>-erc.json <PROJECT>.kicad_sch
kicad-cli sch export netlist -o out/<PROJECT>.net <PROJECT>.kicad_sch
kicad-cli sch export pdf -o schematic.pdf <PROJECT>.kicad_sch
```
Audit `out/<PROJECT>.net` (`0` single-node connected nets, IC pinout/rail cross-check, component count == `BOM.csv`), verify real-wired ratio (`>= 1.8`, `junctions > 0`), and visually inspect `schematic.pdf` (`0` overlapping text/labels on A4/A3).

---

## 2. GSPE Input Protection & Principal Engineer Rules

### Non-Negotiable GSPE Input Protection Order (IEC 61000-4-5)
GSPE standard **overrides** generic reverse-before-CMC order; place components linearly `< 3–8 mm` from connector pads with zero return stubs:
```text
Connector -> Fuse / PTC -> [GDT 230V CM-Only to PE] -> TVS (UPSTREAM!) -> Common-Mode Choke (CMC) -> Reverse Polarity (FET/Schottky) -> Bulk + HF Cap -> Regulator
```
- **Why TVS MUST precede CMC:** Surge current (`IEC 61000-4-5`) shunts directly at the connector instead of saturating/burning thin CMC windings.
- **Mandatory Voltage Margin:** Downstream regulator $V_{\text{in,max}}$ and reverse-polarity FET $V_{DS}$ **MUST exceed** peak TVS clamping voltage $V_C(I_{PP})$, not merely nominal $V_{\text{in}}$!

### Master Principal Engineer Rules (MANDATORY / FORBIDDEN)

| Domain | MANDATORY (WAJIB) | FORBIDDEN (DILARANG) & Failure Mode |
| :--- | :--- | :--- |
| **GDT on DC Buses (`24–60 V`, `±48 VDC`)** | **`Bourns 2036-23-SM` (`230 V ±20%`, min spark `184 V`) Common-Mode ONLY** (`Line→PE`, `RTN→PE`). | **NEVER `90 V` GDT (`2036-09-SM`)** on `24–60 V` / `±48 VDC` buses — causes unextinguished *DC follow-current* fire! |
| **Reverse-Polarity P-FET (`24–48 V`)** | **`Vishay SQJ461EP` (`-100 V / -25 A`)** + `12 V` Gate-Source Zener + `100 kΩ` gate pull-down (or `SS510/SS310 100 V` Schottky). | **NEVER `-30 V` / `-40 V` P-FET (`AOD403`, `AOD4185`)** on `24–48 V` rails — immediately punctures during `53–58 V` TVS surge clamping! |
| **High-Voltage DC Active OVP** | `18–60 V` / `±48 VDC` Telco: **`ADI LTC4380-2` + `2× 150 V N-FET`** (clamps `≤ 70–75 V`). `9–90 V` EV (ISO 7637-2): **`ADI LTC4364-2` + `2× 200 V N-FET`** (clamps `≤ 105 V` before `140 V` `LTC7138`). | Feeding `SMDJ90A` (`V_C = 146 V`) or `SMCJ64CA` (`V_C = 103 V`) directly into `100 V` / `140 V` buck without active clamp. |
| **Unregulated Isolated DC-DC** | **`Mornsun B0505XT-1WR3` SMD** (`3.88 mm` pad gap) or `TRACO TMR/TMV/TEA SIP-7` + **Preload `470 Ω–1 kΩ 0805` (`~10 mA`)** + **Pi-filter** (`4.7–10 µF + 4.7–6.8 µH/FB + 4.7–10 µF`) + **`1 nF Class X1/Y2 SMD 1808`** across moat. | **AVOID `B0505S-1WR3` SIP-4** (`0.84 mm` pad gap violates `2.5 mm` isolation!). Never omit preload (output floats `> 6.0–6.5 V` at idle, killing 5 V ICs). |
| **PE / Shield / Bob-Smith Coupling Cap** | **`SMD 1808 3 kV`** (`Murata GA342`, pad gap `≥ 3.2 mm`, `1 nF–4.7 nF`) parallel `1 MΩ 1206 HV` (or `2× 510 kΩ 1206` series). | **NEVER `1206 2 kV`** on PE/Shield/Bob-Smith — causes surface *flashover/arcing* during 2 kV surge / 8 kV ESD! |
| **Input & Buck Output MLCCs** | Input `9–36 V`: **`100 V X7R` (`1206/1210`)**. Input `90 V`: **`250 V 1812`**. Buck `5 V` output: **`≥ 16 V 1206 X7R`**. Bulk electrolytic: **`105°C` Long-Life (`≥ 5000 h`)**. | **NEVER `50 V` MLCC** on `24–36 V` surge-exposed input; never `0402/0603` high-CV caps on buck outputs (severe DC-bias collapse). |
| **Analog & Stability Dielectric** | **`C0G / NP0` (`50 V`) MANDATORY** for TC/RTD/AI filters (`1206` for `100 nF` RTD), crystals, RF Pi-match/DC-block (`0402`), buck `COMP`, CAN split-term (`4.7 nF`), 125 kHz RFID resonance (`1%`), leak AC excitation (`100 nF`). | **NEVER substitute `X7R`** in precision analog filters (piezoelectric noise & leakage ruin µV thermocouple/RTD accuracy). **Ban `Y5V`/`Z5U` everywhere.** |
| **Watchdog & SWD Anti-Contention** | **`TPS3828-33DBVR`** (*open-drain* `/RESET`, SWD-safe) OR **`TPS3823-33DBVR`** (*push-pull*) + **`R_RST = 1 kΩ`** series to `MCU_NRST` + `100 nF` EFT cap + **`R_WDI = 0 Ω` (DNP during SWD flashing)**. | Connecting push-pull WDT `/RESET` directly to `NRST`+SWD (shorts debugger) or omitting `0 Ω` WDI jumper (constant resets during flashing). |
| **IC Thermal Pad / Pinout Traps** | **`DAC8760IPWP` EP (Pin 25) → `AVSS (-15 VA)`**. **`LDL1117S33R` TAB (Pin 4) → `VOUT (3V3P)`** (+ thermal vias to `In2.Cu`). **`LAN8720AI`**: `LED1/REGOFF` `10 kΩ` PD (`REGOFF=0` internal 1.2 V on) & check `LED2/nINTSEL`. | Connecting `DAC8760` EP to `AGND` or `LDL1117` TAB to `PGND` = **instant hard short**! |
| **Ethernet MDI ESD (`USBLC6-4SC6`)** | Leave **Pin 5 (`VBUS`) = `NC` (*floating*)** on `TX±`/`RX±` MDI lines. | Tying `VBUS` to `3V3` clips `10BASE-T` `5.8 Vpp` swing and breaks link! |
| **I²C Address Collision** | FRAM `MB85RC64V` = **`0x50`**; MAC EEPROM **`24AA025E48`** (`A0=3V3`) = **`0x51`**; Crypto `ATECC608B` = **`0x60`**; pull-up `2.2 kΩ 1%`. | **NEVER `24AA02E48`** (fixed `0x50` without address pins — collides with FRAM `0x50`!). |
| **Modem `1.8 V ↔ 3.3 V` Level Shift** | Directional dual-supply **`TI SN74AXC4T774PWR`**. | **NEVER auto-bidirectional `TXS0104`** on modem UART (one-shot edge-accelerator oscillation!). |
| **Fail-Safe Default States** | RS-485 `DE`: **`10 kΩ` PD** + `RO` `10 kΩ` PU. CAN `TXD`: `10 kΩ` PU. Digital isolators: **`F`-suffix** (`ISO7740F/60F` default-LOW). Relay/DO/Lock MOSFET gate: **`10 kΩ` PD** (OFF / Door LOCKED on reset). Sink DO (`TBD62083`/`ULN2003` 50 V): TVS **`SMBJ30CA`** (`V_C=48.4 V < 50 V`) + `100 nF/100 V`. | Leaving `DE`, actuator gates, or `PHY_nRST`/`SPI SCK` floating during MCU reset/boot (locks factory bus or chatters relays). |
| **Commissioning USB-C & LEDs** | Separate `5.1 kΩ ±1%` on `CC1` & `CC2`; Schottky `SS14` anti-back-power; **Isolated USB (`ADuM3160`/`ISOUSB211`, `2.5 kVrms`) MANDATORY on PLC/HMI/Drive**. LED `D_RX` **Active-LOW to `3V3P`**; light-bar `D_BAR1/2` on dedicated GPIO. | Unisolated USB on industrial PLC/Drive (ground-shift destroys laptop); Active-HIGH `D_RX` stays lit continuously on idle UART! |
| **Precision Sensors & Coin-Cell** | TC CJC `TMP117` on **isothermal island at TC pins** (`≥ 25–35 mm` from heat). Ambient `TMP117`/`SHT45`: **3-sided `1.5 mm` milled thermal relief slot**, zero copper underneath. Water-leak: **`1 kHz` AC excitation (`100 nF C0G`)** + EOL break-detect. Dry-contact: **`2–10 mA` wetting current** (+ `B0505XT` + `470 Ω` on BMS interfaces). 1-Wire: **`PESD5V0U1UL` (`0.8 pF`)**. `CR2477`: **`100 µF / 6.3 V` low-leakage (`<1 µA`) reservoir** + **`Si2301` P-FET** (not Schottky). Solenoid/PLC FRAM hold-up: **`470 µF / 25–50 V`** (`TLV3012/3201` NMI `< 17.5–18 V`, `≥ 10–15 ms` flush to SPI FRAM). | DC excitation on water-leak probes (galvanic corrosion/electrolysis); standard `> 30 pF` TVS on 1-Wire; Schottky on `3 V` coin-cell (wastes `0.3 V`); relying solely on coin-cell instead of FRAM for PLC retention. |
| **Full-Potted IP67 PCBs (Encoders)** | **`Z_max ≤ 2.5 mm`**, **`0` electrolytic caps**, **flex/soft-termination MLCCs**, `≥ 2.0 mm` potting wall clearance, `edge_clearance ≥ 0.50 mm`. | Electrolytic caps in epoxy/PU potting (outgassing/crush rupture during vacuum cure). |
| **High-Speed AC-Coupling** | `100 nF 16 V 0402 X7R` (`220 nF` PCIe Gen3) symmetrically near `TX±` pins + **`L2` GND reference void directly under both `0402` pads**. | Placing AC caps near RX or leaving unbroken `L2` copper under `0402` pads (impedance drop). |

---

## 3. Power Architecture, UVLO & MLCC/Bead Physics

### Topology Selection & Thermal Equations (Run `pcb_calc.py power`)
- **LDO:** Restrict to low-noise analog/RF (`VDDA`), $\Delta V = V_{\text{in}} - V_{\text{out}} \le 1.5\text{–}2\text{ V}$, or light loads ($< 50\text{–}150\text{ mA}$). Verify $V_{\text{in},\min} > V_{\text{out}} + V_{DO}$ and ESR stability:
  $$P_{D,\text{LDO}} = (V_{\text{in},\max} - V_{\text{out}}) I_{\text{out},\max} + V_{\text{in},\max} I_Q, \qquad T_J = T_{A,\max} + P_D \theta_{JA} \le 105^\circ\text{C}$$
- **Synchronous Buck:** Mandatory for large step-down ($24\text{V}\to 5\text{V}/3.3\text{V}$) or loads $> 200\text{ mA}$ ($\eta \approx 85\text{–}95\%$):
  $$P_{D,\text{SMPS}} \approx V_{\text{out}} I_{\text{out}} \frac{1-\eta}{\eta}, \qquad L = \frac{V_{\text{out}}(V_{\text{in},\max}-V_{\text{out}})}{V_{\text{in},\max} f_{sw} \Delta I_L} \quad (\Delta I_L = 0.2\text{–}0.4\,I_{\text{out},\max})$$
  $$I_{L,\text{peak}} = I_{\text{out},\max} + \frac{\Delta I_L}{2} \implies I_{\text{sat}} \ge 1.3\text{–}1.5 \times I_{L,\text{peak}}, \quad I_{\text{rms}} \ge 1.25 \times I_{\text{out},\max}$$
- **Buck Essentials:** 1% feedback divider ($R_{\text{bot}} = 10\text{–}49.9\text{ k}\Omega$), $C_{\text{BOOT}}$ (`100 nF X7R ≥ 16–50 V`), UVLO `EN` divider (start `~7.4–8.4 V` on 9–36 V rails), soft-start cap, open-drain `PG` pull-up (`10–100 kΩ`), and `C0G` Type-II compensation/feed-forward caps.

### Mandatory Dual-Supply `Vin(min)` / UVLO & Backfeed Gate
Whenever a board supports dual power (e.g., **24 V rail + 5 V USB-C** for bench flashing):
1. **Check $V_{\text{in}(\min)}$ minus OR-ing drop on EVERY path:** Diode-ORing worst-case `4.75 V` USB through a Schottky (`0.45–0.55 V` drop → `4.20–4.30 V`) into a 60–100 V buck (`LM5164` $V_{\text{in}(\min)}=6\text{ V}$, `TPS54360B` $4.5\text{ V}$) **prevents USB boot!**
   - **Option A (Recommended):** Keep the HV buck exclusively on `+24V_PROT` ($\to 5\text{V}$ or $3.3\text{V}$); OR `+5V_BUCK` and `+5V_VBUS` via ideal-diode controller (`LM66200`, `TPS2116`) or low-$V_F$ Schottkys into a `3.3 V` LDO/buck rated $V_{\text{in}(\min)} \le 4.0\text{ V}$ (or OR two `3.3 V` rails).
   - **Option B:** Use a 60 V buck explicitly rated $V_{\text{in}(\min)} \le 3.8\text{–}4.2\text{ V}$ (`LMR36520`/`LMR36015`) and verify worst-case margin with `pcb_calc.py power`.
2. **Block Backfeeding:** Never allow 24 V/5 V/3.3 V to backfeed into a host PC's `5V_VBUS` or power an unpowered MCU via GPIO/UART ESD clamp diodes.

### Input Sizing Physics (PTC, Hot-Plug Damping & Reverse Polarity)
- **PTC Polyfuse:** Derate $I_{\text{hold}}$ by **25–40% at $60\text{–}85^\circ\text{C}$** ($I_{\text{hold}}(T_{A,\max}) \ge 1.25\,I_{\text{op},\max}$); voltage rating $\ge V_{\text{in},\max}$.
- **Hot-Plug Damping Cap (24 V DIN-Rail):** Long cable inductance + low-ESR MLCCs ring to **$2\times V_{\text{in}}$ (`48 V+`)**. Place a **`47–220 µF / 50–63 V` `105°C` electrolytic** (medium ESR $0.3\text{–}1\ \Omega$) after reverse-polarity protection to critically damp ringing.
- **Reverse-Polarity Sizing:** `< 0.5 A` → series Schottky (`SS36`/`SS310`/`SS510`). `0.5–10 A` → reversed high-side P-MOSFET (**Drain → $V_{\text{IN}}$, Source → Load**, Gate pull-down `10–100 kΩ`, **MANDATORY `10–12 V` Gate-Source Zener** on 24 V+ rails; rate $V_{DS} > V_{C,\text{TVS}}$, e.g., `SQJ461EP -100 V`). Dual-rail OR-ing / reverse-current blocking → **Ideal Diode Controller** (`LM74700-Q1`, `LTC4359`, `LM66200`) or polarity-agnostic **Ideal Bridge `LT4320`** (`±48 VDC`).

### MLCC DC Bias Derating & Ferrite Bead Damping (ADI AN-1368)
Class II ceramic caps (`X5R`/`X7R`) lose **40%–90%** of rated capacitance under DC bias:

| Case Size | High-CV Value (X5R/X7R) | Effective $C_{\text{eff}}$ at 50% $V_{\text{rated}}$ | Effective $C_{\text{eff}}$ near 100% $V_{\text{rated}}$ |
| :--- | :--- | :--- | :--- |
| **0402** | $1\text{–}4.7\ \mu\text{F}$ (`6.3/10 V`) | **20% – 40%** | **10% – 20%** |
| **0603** | $4.7\text{–}10\ \mu\text{F}$ (`6.3/10 V`) | **25% – 45%** | **10% – 20%** |
| **0805** | $10\text{–}22\ \mu\text{F}$ (`10/16 V`) | **30% – 60%** | **15% – 30%** |
| **0805 / 1206** | $10\ \mu\text{F}$ (`25/50 V`) | **55% – 75%** (at 5–12 V) | **30% – 45%** |
| **Any** | $10\text{–}100\text{ nF}$ (`25/50 V`) | **80% – 95%** | **60% – 80%** |

- **Standard Decoupling:** `100 nF X7R` (`0402`, `16–25 V`) `< 2 mm` per every `VDD` pin + `4.7 µF` (`0603`) per IC side + rail bulk (except USB `VBUS ≤ 10 µF`).
- **Ferrite Bead Damping (ADI AN-1368):** An undamped bead + MLCC peaks switching ripple by **10–15 dB**. Run beads at **$\le 20\text{–}50\%$ of rated DC current**, and damp with either: (a) parallel RC damper $C_{\text{damp}} \ge 3\text{–}4\times C_{\text{bypass}}$ + $R_{\text{damp}} \approx \sqrt{L_{\text{bead}}/C_{\text{bypass}}}$ ($0.5\text{–}2\ \Omega$), (b) lossy polymer/electrolytic bulk ($\text{ESR}\approx 0.5\text{–}2\ \Omega$), or (c) `1–10 Ω` series resistor on `< 20 mA` analog rails (`VDDA`).

---

## 4. MCUs, Crystals & Platform Checklists

### Crystal Oscillator Math (ST AN2867 — Run `pcb_calc.py crystal`)
1. **Load Caps:** $C_1 = C_2 = 2(C_L - C_{\text{stray}})$ ($C_{\text{stray}} \approx 3\text{–}5\text{ pF}$); **always `C0G/NP0 5%`** (never set $C_1 = C_2 = C_L$).
2. **Gain Margin:** $g_{m,\text{crit}} = 4 \cdot \text{ESR}_{\max} \cdot (2\pi f)^2 \cdot (C_0 + C_L)^2$, **Safety Factor** $= g_m / g_{m,\text{crit}} \ge \mathbf{5}$. If $< 5$, choose lower-$C_L$ (`8–12 pF`) and lower-ESR crystal.
3. **Drive Level:** $DL = I_{\text{rms}}^2 \cdot \text{ESR} \le DL_{\max}$ (`100–200 µW`). If exceeded, add $R_{\text{ext}} \approx X_{C2} = 1/(2\pi f C_2)$ in series with `XOUT` and re-verify $SF \ge 5$ using $(\text{ESR} + R_{\text{ext}})$.

### Platform Hardware Checklists

| Platform | Boot / Strapping Rules | Power, Reset & Supervisor | Clocks & Debug |
| :--- | :--- | :--- | :--- |
| **STM32** (F4/G4/H7/G0, AN4488) | `BOOT0`: **`10 kΩ` PD** (never float; optional jumper to `3V3` for DFU). Check `BOOT1` on F1/F4. | `NRST`: `100 nF` + `10 kΩ` PU + `TPS3828` (or `TPS3823 + 1 kΩ` + `0 Ω` DNP WDI). **`VCAP1/2`**: exact datasheet Low-ESR ceramic (`2× 2.2 µF` on F4/H7) to **GND — NEVER `3V3`**! `VDDA`/`VREF+`: damped `FB 600 Ω` + `1 µF || 100 nF` (`VREF+ ≤ VDDA` always). Tie unused `VBAT`/`PDR_ON` to `3V3`. | HSE `8/25 MHz ±20 ppm` + LSE `32.768 kHz` ($SF \ge 5$). 10-pin `1.27 mm` SWD (`SWDIO, SWCLK, NRST, GND, VTREF`). |
| **ESP32 / ESP32-S3** | ESP32: `GPIO0,2,5,12,15` (`GPIO12` = flash V). S3: `GPIO0,3,45,46` (`GPIO45` = `VDD_SPI`). Never load strapping pins with LEDs/pulls that invert boot. | `CHIP_PU` (`EN`): **`10 kΩ` to `3V3` + `1 µF` to GND** (`~10 ms` RC). Supply **`≥ 500 mA` peak** for Wi-Fi TX bursts. Use **`-WROOM-1U` (IPEX→SMA)** inside metal enclosures. `≥ 9` thermal/GND vias under QFN pad. | `40 MHz ±10 ppm`. Native USB-JTAG (`GPIO19/20` on S3) + `UART0` + `GPIO0/EN` buttons. |
| **RP2040** | QSPI `~{CS}`: `10 kΩ` PU + `1 kΩ` series to `BOOTSEL` button to GND. | `VREG_VOUT → DVDD`: `1 µF` low-ESR; `100 nF` per `IOVDD` & `ADC_AVDD`. | `12 MHz` + **mandatory `1 kΩ` on `XOUT`**; **mandatory `27 Ω` on `USB_DP/DM`**. |
| **Raspberry Pi CM4 / Linux SoC (RK3568J)** | `nRPIBOOT` low for eMMC flash; `EEPROM_nWP` low if write-protecting. | **ZERO BACK-POWERING** before main `+5V`/PMIC rail rises (power all I/O pulls from SoC output rail, e.g., `CM4_3V3_OUT`). RK3568J: pair with `RK809-5` PMIC for DDR4/core sequencing. | PCIe `85/100 Ω` (`100/220 nF` TX AC caps + L2 void), HDMI/LVDS `100 Ω`, USB `90 Ω`. |

---

## 5. Interfaces, PoE+ & Inductive Loads

- **I²C (TI SLVA689 / NXP UM10204 — `pcb_calc.py i2c`):**
  $$R_{p(\min)} = \frac{V_{DD}-V_{OL}}{I_{OL}}, \qquad R_{p(\max)} = \frac{t_r}{0.8473 \cdot C_b}$$
  Sm (`100 kHz`): $t_r \le 1000\text{ ns}, C_b \le 400\text{ pF}, I_{OL}=3\text{ mA}$; Fm (`400 kHz`): $t_r \le 300\text{ ns}, C_b \le 400\text{ pF}$; Fm+ (`1 MHz`): $t_r \le 120\text{ ns}, C_b \le 550\text{ pF}, I_{OL}=20\text{ mA}$. **One pull-up set per segment** (`2.2 kΩ 1%` typical GSPE internal I²C). Level shifting: `BSS138` (100 kHz) or `PCA9306`/`TCA9517` (400 kHz–1 MHz).
- **SPI:** Place **`22–33 Ω` series source termination** at the **driver pin** (`SCK`/`MOSI` at master, `MISO` at slave) whenever $l \ge l_{\text{crit}}$ (`pcb_calc.py critical-length`) or $f_{\text{SCK}} \ge 10\text{ MHz}$; `10 kΩ` pull-ups on `~{CS}`, `/WP`, `/HOLD`; `10 kΩ` PD on isolated `SCK` if needed.
- **USB 2.0 & USB-C:**
  1. **TWO separate `5.1 kΩ ±1%` pull-downs** (`CC1→GND`, `CC2→GND`) — **NEVER short `CC1`–`CC2`** (breaks E-Marked cables!).
  2. Tie `A6–B6` (`D+`) and `A7–B7` (`D-`) at connector pads with zero stub; keep $1\ \mu\text{F} \le C_{\text{VBUS}} \le 10\ \mu\text{F}$.
  3. Flow-through ESD **`< 1 pF` HS / `< 3 pF` FS** (`USBLC6-2SC6`, `TPD2EUSB30`); shield shell → `PE_CHASSIS` via `2× 510 kΩ (1206) || 4.7 nF 3 kV (1808)` (never float).
  4. **PLC/HMI/Drive:** Mandatory `2.5 kVrms` USB isolator (`ADuM3160` / `ISOUSB211`).
- **RS-485 / Modbus RTU:**
  - Exact GSPE edge chain: `Terminal (A+, B-, SG)` → `PTC 100–120 mA / 60 V` (or `2× 10 Ω` pulse-proof `1206`) → **Asymmetric TVS `SM712-02HTG` (`+12 V / -7 V`, NEVER `±5 V`!)** → `CMC ACM4532-102` → switchable `120 Ω 0.25 W 1206` (or split `60+60 Ω + 10 nF`) + optional one-point fail-safe bias (`470–560 Ω`) → isolated true-failsafe transceiver (`ISO1410BDWR` / `CA-IS3082W` / `THVD1410DR` 1/8-UL for 32+ nodes).
  - **`DE` pull-down `10 kΩ`**, `RO` pull-up `10 kΩ`; `SG` pin via `100 Ω 1206 || 10 nF 1 kV` to `GND_ISO` (limits ground-loop current); galvanic isolation `≥ 2.5 kVrms`.
- **CAN / CAN-FD (ISO 11898-2):** `Connector → PESD2CAN → CMC TDK ACT45B-510 → Split Termination (60.4 Ω 1% — 4.7 nF 50–100 V C0G to GND_ISO — 60.4 Ω 1%) → TI ISO1042DWR/DWVR` (`5 kVrms`); `TXD` `10 kΩ` PU on logic side.
- **Ethernet, Daisy-Chain Auto-Bypass & PoE/PoE+:**
  - 4-layer keepout moat (`≥ 1.5 kVrms`) under MagJack magnetics; RMII/RGMII `22–33 Ω` series damping + `MDIO 1.5 kΩ` PU; verify current-mode (`4× 49.9 Ω 1%` to `VDD_PHY` + `100 nF` CT) vs voltage-mode PHY.
  - **Bob Smith:** `4× 75 Ω 1%` → **`1 nF 3 kV SMD 1808`** (`|| 1 MΩ 1206 HV`) to `PE_CHASSIS`. **PoE exception:** insert `10–100 nF / 100 V` DC-blocking caps in series with each `75 Ω` branch!
  - **MDI ESD:** `USBLC6-4SC6` with **`VBUS (Pin 5) = NC`**.
  - **2-Port Auto-Bypass (`ADAM-62xx/63xx`):** `LAN9303I`/`KSZ8863` + `4× DPDT 5 V` relays (`G6K-2F-Y`/`IM43GR`), NC contacts pass `J1A ↔ J1B` directly with zero switch-IC stub when power or WDT fails.
  - **PoE / PoE+ (`48–54 V`, `≥ 1.5 kVrms` moat):** Dual full-bridge (`2× MBS6S` or ideal bridge `FDMQ8205A` for Mode A+B) → `SMBJ58CA` → PD (`TPS23751` with `R_DET = 24.9 kΩ 1%` + `R_CLS 1%`) or PSE (`TPS23881` + `720 mA/pair` magnetics `Wurth 7490220120`).
- **Relays & Inductive Loads:**
  - **Snappy Release:** Prefer **Zener + blocking diode** over bare flyback diode (bare diodes slow release `3×–10×`, causing contact arcing/welding; rate driver $V_{DS} \ge 2\times V_{\text{peak}}$).
  - **Fail-Safe Drivers:** Verify MOSFET $R_{DS(\text{on})}$ at **$V_{GS} = 3.0\text{ V}$** (not $V_{GS(\text{th})}$!), `100 Ω` series gate + `10 kΩ` PD; BJT forced $\beta = 10$; optocoupler CTR derated **50%** (`TLP292-4` DI: `3.9–5.2 kΩ 1206` + `750 Ω` IEC 61131-2 bleeder + `SMF33CA`). Gate relay drivers via `74AHCT541` (`OE#` `10 kΩ` PU) or `AND NRST` for zero boot chatter.
  - **AC Contact Snubber:** For inductive `220/250 VAC` loads, provide `47–100 Ω 1 W + 47–100 nF Class X2` RC snubber (or `MOV 275 VAC`) across `COM–NO`.

---

## 6. Derating, BOM Hygiene & GSPE Master BOM

### Quantitative Component Derating (IPC-9592B / NASA EEE-INST-002)

| Component | Industrial Target | Commercial Floor | Critical Trap |
| :--- | :--- | :--- | :--- |
| **Resistors** | $P \le 50\%$, $V \le 75\%$ | $P \le 80\%$ | `0402` max working voltage is only `50 V`; use `3–4× 1206` series for HV dividers. |
| **MLCC (X5R/X7R)** | $V_{DC} \le 50\%$ (`2×–3×` rating) | $V_{DC} \le 60\%$ | 40–90% DC-bias collapse; verify $C_{\text{eff}}$; `100 V` on `24–36 V` surge inputs. |
| **Al Electrolytic** | $V \le 60\text{–}75\%$, $I_{\text{rip}} \le 75\%$, **`105°C`** | $V \le 80\%$ | Lifetime doubles per 10 °C below rated temp (`≥ 5000 h`); ban in potted IP67. |
| **Tantalum / Polymer** | $\le 30\text{–}50\%$ ($\text{MnO}_2$) / $\le 60\text{–}70\%$ (Polymer) | $\le 50\%$ / $\le 80\%$ | $\text{MnO}_2$ ignites on inrush; prefer Polymer (`10TPE100M`) or MLCC. |
| **MOSFETs / Diodes** | $V \le 70\%$, $I \le 60\text{–}70\%$, $T_J \le 105^\circ\text{C}$ | $V \le 80\%$, $T_J \le 110^\circ\text{C}$ | $R_{DS(\text{on})}$ rises `1.5–2×` at `125°C`; Schottky reverse-leakage thermal runaway. |
| **Inductors** | $I_{\text{peak}} \le 70\text{–}75\%\ I_{\text{sat}}$, $\Delta T \le 40^\circ\text{C}$ | $I_{\text{peak}} \le 80\%\ I_{\text{sat}}$ | Core saturation collapses $L$ and destroys buck FET. |
| **PTC Polyfuses** | $I_{\text{op},\max} \le 75\text{–}80\%\ I_{\text{hold}}(T_{A,\max})$ | $\le 80\%$ derated | $I_{\text{hold}}$ drops 25–40% at `60–85°C`. |

### JLCPCB/LCSC Optimization & Zero-Trust Pinout Audit
- **Basic vs. Extended:** Consolidate passives to JLCPCB Basic (`$0` vs `$3/line` Extended): `0603` default, `0402` for MCU bypass/high-speed damping, `0805/1206` for bulk/surge/HV; avoid `0201`. Require `> 1,000` pcs stock (prototype) / `> 10,000` pcs (production); reject EOL/NRND.
- **Zero-Trust Pinout Audit:** Verify every symbol/footprint pin-by-pin against its datasheet: SOT-23 variants, QFN/HTSSOP exposed pad electrical net (`GND` vs `SW` vs `AVSS` vs `VOUT`), 4-pad crystal GND pins, diode/cap polarity, CMC winding pins (`1↔4`, `2↔3`), MagJack pinout (`HR911105A`), and JLCPCB CPL `0°` rotation offsets.

### GSPE Industrial Master BOM (`-40~+85°C` Approved MPNs)

| Category | Function | Primary Approved MPN(s) | Critical `BOM_Note` |
| :--- | :--- | :--- | :--- |
| **MCU / SoC / DSP / FPGA** | Compact / IO / Thermostat / Sensor | `STM32H743/H753VIT6`, `STM32F407/F427VIT6`, `STM32G474RET6`, `STM32G031/G071/C011` | `100 nF 0402` per `VDD` + damped `FB_VDDA` |
| | Wi-Fi + BLE / Linux SoC / HMI | `ESP32-S3-WROOM-1U`, `RK3568J`, `i.MX8M Mini/Plus`, `STM32MP157F`, `MT7628AN`, `T113-i` | `-1U` + SMA mandatory in metal `C1/C2` |
| | FOC Motor DSP & RT FPGA | `TI TMS320F28379D` / `F280049C`; `Gowin GW2A-LV18` / `Lattice ECP5` | Hardware Trip-Zone `< 1 µs`; FPGA parses BiSS-C/EnDat |
| **Power & OVP** | Buck `9–36 V` / `18–90 V` / Secondary | `LMR36510ADDA`, `TPS54360BDDA`, `LM5164DDAR`, `LM5145`, `LTC7138`; `TLV62569`, `MP2315` | Shielded inductor; `1206 X7R` output caps |
| | Active OVP, Reverse & Low-Noise LDO | `LTC4380-2` (`≤75 V`), `LTC4364-2` (`≤105 V`), `SQJ461EP (-100 V)`, `LM74700-Q1`, `LT4320`, `TPS7A2033`/`7A1633`/`7A2433` | Never `AOD403`/`AOD4185` on 24–48 V |
| | AC-DC, Flyback & Isolated DC-DC | `Mornsun LD15-23B24R2` (`85–528 VAC`), `LH25-23B24R2`, `EPP-150-54`, `UCC28C43`; **`B0505XT-1WR3` SMD**, `TRACO TMR/TMV/TEA`, `SN6501` | `B0505XT` + **`470 Ω` preload** + Pi-filter + `1808 X1/Y2` |
| **WDT / Mem / Crypto** | Watchdog, FRAM, Flash & Secure Elem | `TPS3828-33DBVR` (OD), `TPS3823-33DBVR` (`+1 kΩ`), `MB85RS512T` / `CY15B104Q` (SPI FRAM), `MB85RC64V` (`0x50`), `24AA025E48` (`0x51`), `W25Q128JV`, `ATECC608B` (`0x60`) | `0 Ω` DNP on `WDI`; never `24AA02E48` |
| **Comms & RF** | Iso RS-485, Iso CAN, Iso Digital/USB | `ISO1410BDWR`, `ADM2587E`, `CA-IS3082W`, `THVD1410/1450`; `ISO1042DWR`; `ISO7740F/41/60F/61`; `ADuM3160` / `ISOUSB211` | `DE` `10 kΩ` PD; `F`-suffix default-LOW |
| | Ethernet, EtherCAT, PoE | `LAN8720AI`, `LAN9303I`, `KSZ8863`, `DP83867IR`, `RTL8367S`, `AX58100`, `LAN9253`, `netX 90`, `HR911105A`, `TPS23881`, `TPS23751` | 4L magnetics keepout; `1808 3 kV` Bob-Smith |
| | Cellular 4G/5G, SIM, Shifter, RF | `EG915U`, `ML307C`, `EC200A`, `EG25-G`, `RM520N-GL`, `MT7916AN`, `TXS02326`, **`SN74AXC4T774PWR`**, `PN532`, `LFB182G45SG9A272` + `2450AT18B100` | Never `TXS0104`; `3.8 V` polymer cap bank |
| **AFE, I/O & Drive** | Precision Temp / AI / AO / Sensors | `ADS124S08`, `AD7124-8`, `MAX31865` (`RREF 430 Ω 0.01%`), `TMP117`, `SHT45`, `REF5025`, `ADS8688`, `DAC8760IPWP`, `TMUX1104`, `ADPD188BI`, `LSM6DS3TR-C` | `C0G` filters; `DAC8760` EP = `AVSS`! |
| | DI / DO / Relay / Gate / Encoders | `CLT01-38SQ7`, `TLP292-4`/`2361`, `VNI8200XP`, `TBD62083`, `AM26LS31/32`, `G5LE-1`, `G2RL-1A-E`, `G6K-2F-Y`, `DRV8874`; `UCC21520DW`, `AMC1306M25`, `AMC1311BDWV`, `AD2S1210`, `iC-MU`, `MT6835`, `DRV5055` | `SMBJ30CA` on 50 V sink DO; `470 µF` lock hold-up |
| **EMC & Safety** | TVS, GDT, MOV, CMC, Safety Caps | `SMCJ30/33/36/60/64(C)A`, `SMDJ90A`, `SM712`, `PESD2CAN`, `USBLC6-2/4SC6`, `ESDA6V1`, `SRV05-4`, `PESD5V0U1UL`; **`Bourns 2036-23-SM`** (230 V CM); `MOV 14D471/511/911K`; `ACM4520/7060`, `ACT45B-510`; **`GA342 1808 3 kV`**, **`DE1E3RA Class Y1 500 VAC`**, `B32924H 480 VAC X2` | `USBLC6 VBUS=NC`; `1808 3 kV` PE/Shield |

---

## 7. EMC, AC Mains, HV Drive, RF 50Ω & SIL-3 STO

### Industrial EMC & Safety Targets *(All Lab Status Remains `PENDING` Until Physical Test!)*
- **ESD (`IEC 61000-4-2`):** Contact `±4 kV` (design target `±6 kV`), Air `±8 kV` — edge TVS `< 3 mm` from connector pins.
- **EFT/Burst (`IEC 61000-4-4`):** `±2 kV / 5 kHz` on power & signal ports — CMCs + `Y1`/`1808 3 kV` PE bypass.
- **Surge (`IEC 61000-4-5`):** `2 kV CM / 1 kV DM` — 2-stage `Fuse + GDT 230 V CM-Only + TVS` (or `MOV`) upstream of CMC.
- **Automotive Load Dump (`ISO 7637-2`):** `100–120 V` pulses (`P4` EV Tbox) — `SMDJ90A` + `LTC4364-2` (`≤ 105 V`) + `LTC7138`.

### AC Mains (`240 VAC` / `380–480 VAC`), HV Drive & Traction (`540–750 VDC`)
- **Mandatory 2-Board Split (Drives/Servo/Elevator `P9`):** Physically separate **Power & Gate-Driver PCB** (`2–4 oz` Heavy Copper, 100% conformal coated) from **Control PCB** (SELV 4–6L ENIG).
- **AC Mains Primary Protection (`IEC 61800-5-1 / 62368-1`, Reinforced `4–5 kVrms`, Clearance `≥ 6.4 mm` + Milled Slot `≥ 2.0 mm`):**
  - `HRC Fuse (250/500/690 VAC)` → `MOV` (`300/320 VAC` for `240 VAC`; `560–625 VAC` `14D911K`/`V625LA` for `380–480 VAC`) → **`Class X2`** + **`2× 470 kΩ 1206` series bleeder** (`< 1 s` discharge) → `AC Toroidal CMC` → **`Class Y1 500 VAC`** (`8 kV` impulse, creepage `≥ 8 mm`) to `PE` & across primary↔SELV (**NEVER plain MLCC or `Y2`!**).
  - **CRITICAL `380–480 VAC` Ban:** **NEVER use a single `305 VAC Class X2` cap line-to-line on `380–480 VAC`!** Use `480/530 VAC X2` (`TDK B32924H`) or **`2× 305 VAC X2` in series**.
- **HV Sensing Dividers:** Always split working voltage across **`3–4×` series `1206` resistors** (`≤ 250 V`/resistor) + `C0G` filter → `TI AMC1311BDWV` (`5 kVrms`, e.g., `4× 250 kΩ + 2.00 kΩ 0.1%` for `0–1000 V` DC-Link; `3× 100 kΩ + 4.42 kΩ` for `0–135 V` arc; `3× 33 kΩ` for `90 V` EV `KSI/SAFE_IN`).
- **IGBT/IPM Gate Drive:** Isolated `UCC21520DW`/`TLP5214` (`+15 V / -8 V` isolated flyback rails), asymmetric `R_GON (10–15 Ω)` || (`BAS316 + R_GOFF 4.7 Ω`), fail-safe `R_GE = 10 kΩ`, Gate-Emitter `18 V` Zener/TVS, DC-Link **`1.0–2.2 µF 1200 VDC MKP` snubber** directly on `DC+/DC-` pins, and hardware window comparator triggering DSP `Trip-Zone < 1 µs`.
- **HV Traction `540–750 VDC` (`MV600Tr`):** `1200/1700 V` IGBT, `1000 VDC HRC` fuse, `MOV ≥ 820–900 VDC`, **DC Film `MKP 1200 VDC`** (**NEVER `305 VAC X2`!**), `Class Y1 500 VAC / 1500 VDC` (creepage `≥ 10 mm`), clearance **`≥ 8.0 mm` + `2.5 mm` milled slot**, 100% silicone conformal coating.

### RF `50 Ω`, Cellular & Wireless Rules
- **RF `50 Ω` CPWG:** Route `< 18 mm` on `F.Cu` over unbroken `In1.Cu GND`, flanked by `≤ 1.5–1.8 mm` (`< λ/20`) GND via fence; add `100 pF 50 V C0G 0402` DC-block + `0402 Pi-Match` (`0 Ω` + `2× DNP`) right at `SMA/IPEX/FAKRA`. For 2.4 GHz chip antennas (`Johanson 2450AT18B100`), enforce 4-layer copper keepout (`6×12 mm`) and bandpass/harmonic filter (`Murata LFB182G45SG9A272`).
- **Cellular Modem Burst Supply (`+3V8_RF`, `2–4 A` peak):** `≥ 2.5 mm` power trace + multi-decade cap bank directly at `VBAT`: **`2× 100 µF 10 V Polymer` (`10TPE100M`) + `10 µF` + `100 nF` + `33 pF` + `10 pF`**.
- **Dual-SIM / eSIM:** `TXS02326`/`FSA2567` MUX, traces `< 50 mm`, `22 Ω 0402` series damping on `RST/CLK/IO`, `< 1 pF` ESD (`ESDA6V1-4BC6/5W6`), `100 nF + 33 pF` at `USIM_VDD`.

### Functional Safety: SIL-3 / PL e STO & Elevator (`GB7588 / EN 81-20`)
- **Dual-Channel Hardware STO:** Two independent `24 V` inputs (`STO1`, `STO2`) through separate `5 kVrms` optocouplers (`2× TLP2361`) **physically interrupt two series switches on the `+15V_GATE` gate-driver supply** while disabling PWM buffers (**complete hardware bypass of MCU/DSP/firmware!**), paired with isolated **EDM readback** to DSP for cross-channel diagnostics.
- **Elevator Safety (`Smile3000` / `ML800`):** 4-channel `110 VAC/DC` HV Door-Lock sensing using **`3× 1206` series resistors** → `5 kVrms` wide-body optocouplers + **`2.0 mm` milled slot**, force-guided safety relays, and `110 VDC` brake excitation with high-efficiency holding PWM.
