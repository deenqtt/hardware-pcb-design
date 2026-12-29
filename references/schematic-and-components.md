# Schematic Design, Components & Protection

> Use `scripts/pcb_calc.py` (`power`, `crystal`, `i2c`, `clearance`, `critical-length`) for quantitative sizing. See `pcb-stackup-routing-si-pi.md` for clearance and stackup, `kicad10-rules-and-routing.md` for `.kicad_dru` rules and `analysis-and-review.md` for transients.
>
> **Part numbers in this file are examples.** They show which property matters. Choose the part for the board in front of you with the method in section 2 and the datasheet of the exact MPN. Approved or banned parts belong in the [project profile](../profiles/README.md).

**Contents:** [1. KiCad 10 Real-Wired Standard & Gate 1](#1-kicad-10-real-wired-standard--gate-1) | [2. Protection & Part Selection by Calculation](#2-protection--part-selection-by-calculation) | [3. Power Architecture, UVLO & MLCC/Bead Physics](#3-power-architecture-uvlo--mlccbead-physics) | [4. MCUs, Crystals & Platform Checklists](#4-mcus-crystals--platform-checklists) | [5. Interfaces, PoE+ & Inductive Loads](#5-interfaces-poe--inductive-loads) | [6. Derating & BOM Hygiene](#6-derating--bom-hygiene) | [7. EMC, AC Mains, HV Drive, RF 50Ω & SIL-3 STO](#7-emc-ac-mains-hv-drive-rf-50ω--sil-3-sto)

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

### Drafting and naming
- Start with [requirements, component research and the pin map](design-evidence.md). Use orthogonal local wires for chains that must be traceable on the page. Use explicit junctions at real branches, scoped names at sheet boundaries, and buses for groups of signals. Keep pins and connections on the project grid.
- Treat wire and junction counts as review hints. A valid series chain can have zero junctions. A bus or hierarchical sheet can legitimately use many labels.
- **Flow & Geometry:** Positive rails point UP, GND points DOWN; signals flow **left → right** (input/protection → IC → output/filter); power flows **top → bottom**; **ZERO 4-way wire junctions** (stagger into two 3-way T-junctions); group blocks in numbered frames (`01`, `02`, ...) with inline engineering formulas (UVLO, divider math, DNP bring-up notes).
- **Official Power Symbols Only:** Always use KiCad power symbols (`+24V_IN`, `+5V0_MAIN`, `+3V3_DIG`, `+3V3_ANA`, `+5V_ISO`, `GND`/`PGND`/`AGND`, `GND_ISO`, `PE_CHASSIS`), never plain net labels for supply rails. Avoid vague `VCC`/`VDD` on multi-rail boards. Never split the primary board GND plane (`PGND`/`AGND` net-tie locally only; `GND_ISO` is strictly galvanically isolated).
- **Pre/Post-Protection Net Separation:** Name nets cleanly across protection stages (`VIN` → `VIN_FUSED` → `VIN_CMC` → `VIN_OK`; `CH0_EXT` → `CH0_PROT`) so KiCad `NetClass` and `.kicad_dru` surge/isolation rules match automatically.
- **Differential & Active-Low Conventions:** Consistent `_P`/`_N` pairs (`USB_D_P`/`USB_D_N`, `ETH_TX0_P`/`ETH_TX0_N`, `RS485_A`/`RS485_B`, `CAN_H`/`CAN_L`) and tilde-brace active-low syntax (`~{RESET}`, `~{CS}`, `~{OE}`).
- **`global_label` / `hierarchical_label`:** Reserved strictly for inter-sheet signals (`SPI`, `I2C`, `UART`, `RMII`, `CHx`) or long-span cross-sheet buses.

### Two-Mode KiCad 10 Generation & Local Library Portability
1. **Mode A — Programmatic S-Expression Builder (Greenfield):** Read stock symbols from KiCad 10 system libraries (`share/kicad/symbols/*.kicad_sym`), **flatten `(extends "...")` inheritance** into embedded `(lib_symbols ...)` so the schematic is 100% self-contained in KiCad 10, compute rotated/mirrored pin coordinates mathematically, and emit wires/junctions/labels/power/`no_connect` strictly on the `1.27 mm`/`2.54 mm` grid (zero off-grid pins).
2. **Mode B — Surgical Editing + `${KIPRJMOD}` Lock (Iterations):** Store custom symbols/footprints locally (`<LIB>.kicad_sym`, `<LIB>.pretty/`) and reference **all** `sym-lib-table` / `fp-lib-table` paths via `${KIPRJMOD}/...` (zero absolute paths).

### Symbol Properties & Design `BOM.csv`
Populate from schematic capture: `Reference`, `Value`, `Footprint`, `Datasheet`, `DNP` (if unpopulated), `MPN`, the supplier number used by the assembler (for example `LCSC`), and **`BOM_Note`** (locks dielectric/package/bring-up constraints, e.g., `"1206 C0G 50V — NO X7R substitution"` or `"0R DNP during SWD bring-up"`). Export locked design `pcb/rev-x/BOM.csv` with columns: `Refs, Value, Footprint, Qty, Status (FIT/DNP), MPN, LCSC, BOM_Note`.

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
Compare `out/<PROJECT>.net` against the independently reviewed pin map and BOM. Resolve unexplained single-node nets and any pin, pad, rail or net mismatch. Inspect `schematic.pdf` at the intended reading size and resolve overlapping text, labels and unclear paths.

---

## 2. Protection & Part Selection by Calculation

### Input protection order
Start from this order and record the reason for any change:
```text
Connector -> Fuse / PTC -> [GDT or MOV, if the surge level needs it] -> TVS -> Common-mode choke -> Reverse polarity -> Bulk + HF cap -> Regulator
```
- The TVS sits before the choke so that surge current returns at the connector and does not saturate the choke.
- Reverse protection may sit before the TVS when a unidirectional TVS would conduct on reversed input. Then the FET or diode sees the surge directly and must be rated for it.
- Keep the path short, straight through the TVS pads, with no stub.

### Size the protection in this order
1. **Requirement.** Take the standard, level, port type and source impedance from the project requirements ([surge per port](analysis-and-review.md#4-surge-per-port)).
2. **Standoff.** `VRWM` at least the highest continuous input, including supply tolerance.
3. **Current.** `Ipp = (Vsurge - Vc) / Zsource`, for each coupling mode.
4. **Clamp.** Find `Vc` at that current and the highest junction temperature. The rated `Vc` applies only at the rated current.
5. **Limit.** The absolute maximum of every part behind the clamp must exceed `Vc` with margin: regulator, FET `VDS`, capacitors, gate protection. If it does not, use a higher rated part, a second stage, or active surge protection.
6. **Pulse power.** Compare with the datasheet curve for the actual pulse width.
7. **Failure.** Check one part open and one part short.

### GDT on a DC bus
Two separate checks apply. The minimum DC sparkover must exceed the highest line voltage. After a surge, the source must not be able to keep the arc alive: compare the source voltage and current with the holdover condition in the datasheet. If it can, add a series MOV or use the GDT only from line to protective earth, where the fault current is limited. A follow current can start a fire.

### What to check per function

| Function | Decide from | Common failure |
| :--- | :--- | :--- |
| Reverse-polarity FET | `VDS` above the clamp voltage with derating, loss at hot `RDS(on)`, SOA during inrush, gate clamp below `VGS(max)` | FET rated for the nominal rail breaks down during the surge clamp |
| Active surge stopper | Output clamp below the abs. max of the converter, FET SOA for the whole pulse, timer | A TVS alone clamps above the converter rating |
| Isolated DC-DC | Isolation rating **and** type (functional, basic, reinforced), pad gap against the required creepage, minimum load, capacitive-load limit | Unregulated output rises at no load; package pad gap is smaller than the barrier |
| Capacitor across a barrier or to chassis | Safety class (X/Y) from the safety standard, surge and hipot voltage, pad gap | Flashover across a small package; an ordinary MLCC used where a safety part is required |
| Input and output MLCC | Voltage rating against the clamp voltage, effective capacitance under bias, crack risk on inputs | Shorted input capacitor after a surge; unstable converter |
| Precision filter, timing, crystal, RF match | C0G/NP0 when leakage, drift, voltage coefficient or microphonics matter | X7R changes value with voltage and time |
| Supervisor and watchdog | Threshold against the lowest logic voltage, output type (open drain or push-pull), a way to disable it while flashing | Push-pull reset fights the debugger; board resets during programming |
| Exposed pad or tab | The electrical net of the pad in the datasheet. It is **not** always ground: it can be `VOUT`, `SW` or a negative supply | Hard short at first power-on |
| ESD array on a data line | Capacitance, standoff above the signal swing, whether the supply pin may be tied to a rail | Array clips the signal, or feeds a rail that is off |
| I²C devices | Address map of every device, including fixed addresses | Two devices at one address |
| Level shifter | Direction, push-pull or open drain, edge rate, behaviour with one supply off | Auto-direction shifter oscillates on a loaded line |
| Default state | Pulls so that bus drivers, actuators and radios are safe during reset, boot and unplugged cable | Relay chatter or a blocked bus at power-up |
| Service USB on equipment with its own ground | Ground difference between the equipment and the computer. Isolate it when they can differ | Damaged computer or port |
| Temperature and humidity sensor | Distance from heat, thermal slot, copper under the part | Sensor reads the board, not the air |
| Contact, probe and coin-cell inputs | Wetting current of the contact, AC excitation for probes in liquid, leakage of every part on the cell | Oxidised contact, corroded probe, short battery life |
| Potted board | Height, parts that vent (electrolytics), stress on ceramic capacitors, heat | Cracked or burst parts after cure |

---

## 3. Power Architecture, UVLO & MLCC/Bead Physics

### Topology Selection & Thermal Equations (Run `pcb_calc.py power`)
- **LDO:** Restrict to low-noise analog/RF (`VDDA`), $\Delta V = V_{\text{in}} - V_{\text{out}} \le 1.5\text{–}2\text{ V}$, or light loads ($< 50\text{–}150\text{ mA}$). Verify $V_{\text{in},\min} > V_{\text{out}} + V_{DO}$ and ESR stability:
  $$P_{D,\text{LDO}} = (V_{\text{in},\max} - V_{\text{out}}) I_{\text{out},\max} + V_{\text{in},\max} I_Q, \qquad T_J = T_{A,\max} + P_D \theta_{JA} \le 105^\circ\text{C}$$
- **Synchronous Buck:** Preferred for large step-down ($24\text{V}\to 5\text{V}/3.3\text{V}$) or loads $> 200\text{ mA}$ ($\eta \approx 85\text{–}95\%$):
  $$P_{D,\text{SMPS}} \approx V_{\text{out}} I_{\text{out}} \frac{1-\eta}{\eta}, \qquad L = \frac{V_{\text{out}}(V_{\text{in},\max}-V_{\text{out}})}{V_{\text{in},\max} f_{sw} \Delta I_L} \quad (\Delta I_L = 0.2\text{–}0.4\,I_{\text{out},\max})$$
  $$I_{L,\text{peak}} = I_{\text{out},\max} + \frac{\Delta I_L}{2} \implies I_{\text{sat}} \ge 1.3\text{–}1.5 \times I_{L,\text{peak}}, \quad I_{\text{rms}} \ge 1.25 \times I_{\text{out},\max}$$
- **Buck Essentials:** 1% feedback divider ($R_{\text{bot}} = 10\text{–}49.9\text{ k}\Omega$), $C_{\text{BOOT}}$ (`100 nF X7R ≥ 16–50 V`), UVLO `EN` divider (start `~7.4–8.4 V` on 9–36 V rails), soft-start cap, open-drain `PG` pull-up (`10–100 kΩ`), and `C0G` Type-II compensation/feed-forward caps.

### Dual-Supply `Vin(min)` / UVLO & Backfeed Check
Whenever a board supports dual power (e.g., **24 V rail + 5 V USB-C** for bench flashing):
1. **Check $V_{\text{in}(\min)}$ minus OR-ing drop on EVERY path:** Diode-ORing worst-case `4.75 V` USB through a Schottky (`0.45–0.55 V` drop → `4.20–4.30 V`) into a 60–100 V buck (`LM5164` $V_{\text{in}(\min)}=6\text{ V}$, `TPS54360B` $4.5\text{ V}$) **prevents USB boot!**
   - **Option A (Recommended):** Keep the HV buck exclusively on `+24V_PROT` ($\to 5\text{V}$ or $3.3\text{V}$); OR `+5V_BUCK` and `+5V_VBUS` via ideal-diode controller (`LM66200`, `TPS2116`) or low-$V_F$ Schottkys into a `3.3 V` LDO/buck rated $V_{\text{in}(\min)} \le 4.0\text{ V}$ (or OR two `3.3 V` rails).
   - **Option B:** Use a 60 V buck explicitly rated $V_{\text{in}(\min)} \le 3.8\text{–}4.2\text{ V}$ (`LMR36520`/`LMR36015`) and verify worst-case margin with `pcb_calc.py power`.
2. **Block Backfeeding:** Never allow 24 V/5 V/3.3 V to backfeed into a host PC's `5V_VBUS` or power an unpowered MCU via GPIO/UART ESD clamp diodes.

### Input Sizing Physics (PTC, Hot-Plug Damping & Reverse Polarity)
- **PTC Polyfuse:** Derate $I_{\text{hold}}$ by **25–40% at $60\text{–}85^\circ\text{C}$** ($I_{\text{hold}}(T_{A,\max}) \ge 1.25\,I_{\text{op},\max}$); voltage rating $\ge V_{\text{in},\max}$.
- **Hot-Plug Damping Cap (24 V DIN-Rail):** Long cable inductance + low-ESR MLCCs ring to **$2\times V_{\text{in}}$ (`48 V+`)**. Place a **`47–220 µF / 50–63 V` `105°C` electrolytic** (medium ESR $0.3\text{–}1\ \Omega$) after reverse-polarity protection to critically damp ringing.
- **Reverse-Polarity Sizing:** `< 0.5 A` → series Schottky with margin over the clamp voltage. `0.5–10 A` → reversed high-side P-MOSFET (**Drain → $V_{\text{IN}}$, Source → Load**, Gate pull-down `10–100 kΩ`, gate-source Zener below `VGS(max)` whenever the input can exceed it; rate $V_{DS} > V_{C,\text{TVS}}$, see section 2). Dual-rail OR-ing / reverse-current blocking → **Ideal Diode Controller** (`LM74700-Q1`, `LTC4359`, `LM66200`) or polarity-agnostic **Ideal Bridge `LT4320`** (`±48 VDC`).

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
  Sm (`100 kHz`): $t_r \le 1000\text{ ns}, C_b \le 400\text{ pF}, I_{OL}=3\text{ mA}$; Fm (`400 kHz`): $t_r \le 300\text{ ns}, C_b \le 400\text{ pF}$; Fm+ (`1 MHz`): $t_r \le 120\text{ ns}, C_b \le 550\text{ pF}, I_{OL}=20\text{ mA}$. **One pull-up set per segment**. Level shifting: `BSS138` (100 kHz) or `PCA9306`/`TCA9517` (400 kHz–1 MHz).
- **SPI:** Place **`22–33 Ω` series source termination** at the **driver pin** (`SCK`/`MOSI` at master, `MISO` at slave) whenever $l \ge l_{\text{crit}}$ (`pcb_calc.py critical-length`) or $f_{\text{SCK}} \ge 10\text{ MHz}$; `10 kΩ` pull-ups on `~{CS}`, `/WP`, `/HOLD`; `10 kΩ` PD on isolated `SCK` if needed.
- **USB 2.0 & USB-C:**
  1. **TWO separate `5.1 kΩ ±1%` pull-downs** (`CC1→GND`, `CC2→GND`) — **NEVER short `CC1`–`CC2`** (breaks E-Marked cables!).
  2. Tie `A6–B6` (`D+`) and `A7–B7` (`D-`) at connector pads with zero stub; keep $1\ \mu\text{F} \le C_{\text{VBUS}} \le 10\ \mu\text{F}$.
  3. Flow-through ESD **`< 1 pF` HS / `< 3 pF` FS** (`USBLC6-2SC6`, `TPD2EUSB30`); shield shell → `PE_CHASSIS` via `2× 510 kΩ (1206) || 4.7 nF 3 kV (1808)` (never float).
  4. **Equipment with its own ground (PLC, HMI, drive):** Isolate the port when the grounds can differ. Take the isolation rating from the safety analysis (example parts: `ADuM3160`, `ISOUSB211`).
- **RS-485 / Modbus RTU:**
  - Typical edge chain: `Terminal (A, B, reference)` → series PTC or pulse-proof resistor → TVS with standoff above the bus common-mode range (`-7 V` to `+12 V` for RS-485, so an asymmetric part such as `SM712`; a `±5 V` part clamps a valid bus) → optional CMC → `120 Ω` termination only at the cable ends → optional single fail-safe bias → transceiver. Choose isolation, unit load and data rate from the node count, cable length and ground difference.
  - **`DE` pull-down `10 kΩ`**, `RO` pull-up `10 kΩ`; `SG` pin via `100 Ω 1206 || 10 nF 1 kV` to `GND_ISO` (limits ground-loop current).
- **CAN / CAN-FD (ISO 11898-2):** `Connector → PESD2CAN → CMC TDK ACT45B-510 → Split Termination (60.4 Ω 1% — 4.7 nF 50–100 V C0G to GND_ISO — 60.4 Ω 1%) → TI ISO1042DWR/DWVR` (`5 kVrms`); `TXD` `10 kΩ` PU on logic side.
- **Ethernet, Daisy-Chain Auto-Bypass & PoE/PoE+:**
  - 4-layer keepout moat (`≥ 1.5 kVrms`) under MagJack magnetics; RMII/RGMII `22–33 Ω` series damping + `MDIO 1.5 kΩ` PU; verify current-mode (`4× 49.9 Ω 1%` to `VDD_PHY` + `100 nF` CT) vs voltage-mode PHY.
  - **Bob Smith:** `4× 75 Ω 1%` → **`1 nF 3 kV SMD 1808`** (`|| 1 MΩ 1206 HV`) to `PE_CHASSIS`. **PoE exception:** insert `10–100 nF / 100 V` DC-blocking caps in series with each `75 Ω` branch!
  - **MDI ESD:** `USBLC6-4SC6` with **`VBUS (Pin 5) = NC`**.
  - **2-Port Auto-Bypass (daisy chain):** 2-port switch IC + signal relays rated for the data rate; NC contacts pass `J1A ↔ J1B` directly with zero switch-IC stub when power or WDT fails.
  - **PoE / PoE+ (`48–54 V`, `≥ 1.5 kVrms` moat):** Dual full-bridge (`2× MBS6S` or ideal bridge `FDMQ8205A` for Mode A+B) → `SMBJ58CA` → PD (`TPS23751` with `R_DET = 24.9 kΩ 1%` + `R_CLS 1%`) or PSE (`TPS23881` + `720 mA/pair` magnetics `Wurth 7490220120`).
- **Relays & Inductive Loads:**
  - **Snappy Release:** Prefer **Zener + blocking diode** over bare flyback diode (bare diodes slow release `3×–10×`, causing contact arcing/welding; rate driver $V_{DS} \ge 2\times V_{\text{peak}}$).
  - **Fail-Safe Drivers:** Verify MOSFET $R_{DS(\text{on})}$ at **$V_{GS} = 3.0\text{ V}$** (not $V_{GS(\text{th})}$!), `100 Ω` series gate + `10 kΩ` PD; BJT forced $\beta = 10$; optocoupler CTR derated **50%** (`TLP292-4` DI: `3.9–5.2 kΩ 1206` + `750 Ω` IEC 61131-2 bleeder + `SMF33CA`). Gate relay drivers via `74AHCT541` (`OE#` `10 kΩ` PU) or `AND NRST` for zero boot chatter.
  - **AC Contact Snubber:** For inductive `220/250 VAC` loads, provide `47–100 Ω 1 W + 47–100 nF Class X2` RC snubber (or `MOV 275 VAC`) across `COM–NO`.

---

## 6. Derating & BOM Hygiene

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

### Sourcing & Zero-Trust Pinout Audit
- **Sourcing:** Reduce the number of different parts, and check stock, minimum order and lifecycle (reject EOL/NRND) at the distributor or assembler of the project. Stock must cover the build plus attrition. Record a checked alternate for parts with one source. Example: JLCPCB charges a setup fee per Extended part type and none for Basic parts, so reusing Basic passives lowers cost there. Pick the package size from voltage, power, bias derating and the hand-work planned.
- **Zero-Trust Pinout Audit:** Verify every symbol/footprint pin-by-pin against its datasheet: SOT-23 variants, QFN/HTSSOP exposed pad electrical net (`GND` vs `SW` vs `AVSS` vs `VOUT`), 4-pad crystal GND pins, diode/cap polarity, CMC winding pins (`1↔4`, `2↔3`), MagJack pinout, and the assembler's `0°` rotation offsets.

---

## 7. EMC, AC Mains, HV Drive, RF 50Ω & SIL-3 STO

### EMC targets
Take levels from the product or generic EMC standard for the environment and market, then from the customer contract. Record the edition. Lab results stay `PENDING` until tested.

| Test | Basic standard | What to decide per port |
| :--- | :--- | :--- |
| ESD | IEC 61000-4-2 | Contact and air level, accessible points, criterion during and after the pulse |
| Fast transient (EFT) | IEC 61000-4-4 | Level for power and signal ports, repetition rate, cable length that brings a port into scope |
| Surge | IEC 61000-4-5 | Line-to-line and line-to-ground level, coupling network, outdoor or long cables |
| Conducted and radiated RF | IEC 61000-4-6, IEC 61000-4-3 | Level, frequency range, sensitive analog functions |
| Vehicle supply | ISO 7637-2, ISO 16750-2 | 12 V or 24 V system, load dump with or without central suppression |
| Emissions | CISPR 32, CISPR 11 or the product standard | Class A or B |

### AC Mains (`240 VAC` / `380–480 VAC`), HV Drive & Traction (`540–750 VDC`)
> Distances and capacitor classes below are typical examples. Derive the real ones from the product safety standard, working voltage, overvoltage category, pollution degree, material group and altitude. Work above touch-safe voltage needs review by a qualified person.

- **2-Board Split (drives, servo, elevator):** Consider separating the **Power & Gate-Driver PCB** (`2–4 oz` Heavy Copper, 100% conformal coated) from **Control PCB** (SELV 4–6L ENIG).
- **AC Mains Primary Protection (`IEC 61800-5-1 / 62368-1`, Reinforced `4–5 kVrms`, Clearance `≥ 6.4 mm` + Milled Slot `≥ 2.0 mm`):**
  - `HRC Fuse (250/500/690 VAC)` → `MOV` (`300/320 VAC` for `240 VAC`; `560–625 VAC` `14D911K`/`V625LA` for `380–480 VAC`) → **`Class X2`** + **`2× 470 kΩ 1206` series bleeder** (`< 1 s` discharge) → `AC Toroidal CMC` → **`Class Y1 500 VAC`** (`8 kV` impulse, creepage `≥ 8 mm`) to `PE` & across primary↔SELV (**NEVER plain MLCC or `Y2`!**).
  - **CRITICAL `380–480 VAC` Ban:** **NEVER use a single `305 VAC Class X2` cap line-to-line on `380–480 VAC`!** Use `480/530 VAC X2` (`TDK B32924H`) or **`2× 305 VAC X2` in series**.
- **HV Sensing Dividers:** Always split working voltage across **`3–4×` series `1206` resistors** (`≤ 250 V`/resistor) + `C0G` filter → `TI AMC1311BDWV` (`5 kVrms`, e.g., `4× 250 kΩ + 2.00 kΩ 0.1%` for `0–1000 V` DC-Link; `3× 100 kΩ + 4.42 kΩ` for `0–135 V` arc; `3× 33 kΩ` for `90 V` EV `KSI/SAFE_IN`).
- **IGBT/IPM Gate Drive:** Isolated `UCC21520DW`/`TLP5214` (`+15 V / -8 V` isolated flyback rails), asymmetric `R_GON (10–15 Ω)` || (`BAS316 + R_GOFF 4.7 Ω`), fail-safe `R_GE = 10 kΩ`, Gate-Emitter `18 V` Zener/TVS, DC-Link **`1.0–2.2 µF 1200 VDC MKP` snubber** directly on `DC+/DC-` pins, and hardware window comparator triggering DSP `Trip-Zone < 1 µs`.
- **HV Traction `540–750 VDC`:** `1200/1700 V` IGBT, `1000 VDC HRC` fuse, `MOV ≥ 820–900 VDC`, **DC Film `MKP 1200 VDC`** (**NEVER `305 VAC X2`!**), `Class Y1 500 VAC / 1500 VDC` (creepage `≥ 10 mm`), clearance **`≥ 8.0 mm` + `2.5 mm` milled slot**, 100% silicone conformal coating.

### RF `50 Ω`, Cellular & Wireless Rules
- **RF `50 Ω` CPWG:** Route `< 18 mm` on `F.Cu` over unbroken `In1.Cu GND`, flanked by `≤ 1.5–1.8 mm` (`< λ/20`) GND via fence; add `100 pF 50 V C0G 0402` DC-block + `0402 Pi-Match` (`0 Ω` + `2× DNP`) right at `SMA/IPEX/FAKRA`. For 2.4 GHz chip antennas (`Johanson 2450AT18B100`), enforce 4-layer copper keepout (`6×12 mm`) and bandpass/harmonic filter (`Murata LFB182G45SG9A272`).
- **Cellular Modem Burst Supply (`+3V8_RF`, `2–4 A` peak):** `≥ 2.5 mm` power trace + multi-decade cap bank directly at `VBAT`: **`2× 100 µF 10 V Polymer` (`10TPE100M`) + `10 µF` + `100 nF` + `33 pF` + `10 pF`**.
- **Dual-SIM / eSIM:** `TXS02326`/`FSA2567` MUX, traces `< 50 mm`, `22 Ω 0402` series damping on `RST/CLK/IO`, `< 1 pF` ESD (`ESDA6V1-4BC6/5W6`), `100 nF + 33 pF` at `USIM_VDD`.

### Functional Safety: SIL-3 / PL e STO & Elevator (`GB7588 / EN 81-20`)
- **Dual-Channel Hardware STO:** Two independent `24 V` inputs (`STO1`, `STO2`) through separate `5 kVrms` optocouplers (`2× TLP2361`) **physically interrupt two series switches on the `+15V_GATE` gate-driver supply** while disabling PWM buffers (**complete hardware bypass of MCU/DSP/firmware!**), paired with isolated **EDM readback** to DSP for cross-channel diagnostics.
- **Elevator Safety:** 4-channel `110 VAC/DC` HV Door-Lock sensing using **`3× 1206` series resistors** → `5 kVrms` wide-body optocouplers + **`2.0 mm` milled slot**, force-guided safety relays, and `110 VDC` brake excitation with high-efficiency holding PWM.
