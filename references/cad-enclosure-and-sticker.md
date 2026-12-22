# CAD-as-Code Enclosures, Mechanical Contract & 1:1 Stickers

Parametric 3D enclosures (`manufacturing/cad/case.py`) and 1:1 front-panel stickers (`manufacturing/cad/sticker.py`) are 100% code-driven so PCB-to-enclosure alignment stays mathematically locked at **`0.00 mm`** across revisions and passes automated OpenCASCADE interference verification before 3D printing or tooling.

---

## 1. Local CAD-as-Code Toolchain (`gspe-python`)

Always execute CAD and artwork scripts with `~/.local/bin/gspe-python` (Python 3.12.3 venv `~/.venvs/gspe-pcb`).

| Function | Local Package (Installed) | Usage & Constraints |
|---|---|---|
| **B-Rep Solid Modeling** | **`build123d` `0.15.0`** (OpenCASCADE `nanocct`) | **MANDATORY.** Use `build123d` — **do NOT import `cadquery`** (`cadquery` and standalone `OCP` are not installed in `gspe-python`). |
| **STL Verification & Projections** | `trimesh` `5.2.5` + `matplotlib` `3.11.2` | Watertight/manifold checks, B-Rep vs mesh volume parity, automated `Multiview.png` & `Exploded.png` projections. |
| **1:1 Sticker & Faceplate Artwork** | `matplotlib` + `PIL` (`13.0.0`) + `ezdxf` `1.4.5` | Dual output: `≥ 200 DPI` PNG review preview + `1:1` vector PDF (`reportlab`/`cairosvg`/`matplotlib`) and/or DXF (`ezdxf`) for die-cut/laser/silkscreen. |
| **Geometry / Math Helpers** | `numpy`, `scipy`, `shapely`, `svgwrite` | 2D profile checks, keepout clearance polygons, vector drawings. |

**Single-Command Reproducible Build:** Running `gspe-python manufacturing/cad/case.py` must deterministically read locked dimensions (from `MECHANICAL-CONTRACT.md` constants or extracted from `*.kicad_pcb` / `Envelope.csv`) and regenerate `.step`, separate `.stl` parts, `Multiview.png`, `Exploded.png`, and `checks.json`.

---

## 2. Mechanical Contract SSoT, Datum Transform & Z-Stackup

Every product workspace locks a Single Source of Truth in `MECHANICAL-CONTRACT.md`. All items marked **LOCKED** must maintain **`0.00 mm` parity** between `*.kicad_pcb` and `case.py`.

### 2.1 Mandatory Datum Conversion (`kicad_to_cad`)
- **KiCad 10 Absolute (`F.Cu`, top view):** `+X` right, **`+Y` down**, board center at `(BOARD_CENTER_X, BOARD_CENTER_Y)`.
- **CAD 3D (`Build123d`):** board center at `(0.00, 0.00)`, `+X` right, **`+Y` up**, `+Z` toward front/top cover.
- **Required Helper in `case.py`:**
  ```python
  def kicad_to_cad(kx: float, ky: float) -> tuple[float, float]:
      return (kx - BOARD_CENTER_X, BOARD_CENTER_Y - ky)
  ```

### 2.2 Required Sections in `MECHANICAL-CONTRACT.md`
1. **Coordinate Datum:** `BOARD_CENTER_X`, `BOARD_CENTER_Y`, and exact `kicad_to_cad` formula.
2. **PCB Outline (`Edge.Cuts`, LOCKED):** `W × H`, corner style/radius, absolute KiCad corner coords, PCB thickness (`1.6 mm` standard; `1.0`/`1.2 mm` where specified), minimum copper-to-edge/slot clearance **`≥ 0.40 mm`**, `Z_PCB_BOT`, `Z_PCB_TOP`.
3. **Mounting Holes (`H1..Hn`, LOCKED):** Ref, function, KiCad `(X, Y)`, CAD `(X, Y)`, NPTH/PTH diameter, `F.Cu`/`B.Cu` copper keepout diameter, target fastener + blind wall thickness.
4. **Edge Connectors & External I/O (LOCKED):** Ref, function, footprint, Pin-1 KiCad `(X, Y)`, rotation (`0°`/`180°`), board-edge overhang, enclosure window (`W × H`), and verified **Left → Right pin order** (explicitly flag `180°` reversals).
5. **Front-Panel UI Elements (LOCKED):** LEDs, buttons, DIP switches, displays — KiCad & CAD `(X, Y)`, rotation, cover cutout / light-pipe / riser spec, and component keepout radius.
6. **Z-Axis Height Envelope:** Available CAD clearance vs maximum allowed component height split across `F.Cu` center zone, `F.Cu` perimeter/collar zone, and `B.Cu` underside (noting floor stiffening rib coordinates).

### 2.3 Vertical Tolerance Stack-Up (Explicit Constants in `case.py`)
Declare every Z plane explicitly from the exterior base plane (`Z = 0.0 mm`):
1. **`Z = 0.0 mm`:** Exterior bottom of `Base` (DIN-rail / wall mounting plane).
2. **`Z_FLOOR = 2.0 – 2.5 mm`:** Base floor thickness (plus `1.5 mm` internal stiffening ribs with **`≥ 1.5 mm` clearance** to `B.Cu` solder tails).
3. **`Z_PCB_BOT = Z_FLOOR + 3.0 mm` (min):** Underside `B.Cu` clearance. **Mandatory `0` SMD components on `B.Cu` for `C1–C4`**; trim THT leads **`≤ 1.2 mm`**.
4. **`Z_PCB_TOP = Z_PCB_BOT + PCB_THICKNESS`** (`+1.60 mm` nominal).
5. **`Z_INNER_ROOF`:** Must maintain **`≥ 0.80 mm` safety margin** above the tallest `F.Cu` component (including connector/relay/capacitor height tolerances). Separate center vs collar Z caps on stepped covers. **`C3` (12 mm slice) hard limit: `Z_F.Cu ≤ 6.0 mm`**.
6. **`Z_OUTER_TOP`:** Exterior cover top surface.
7. **Thermal Pad Compression (4G/5G Modem, SoC, Power Buck):** Set gap between RF shield/IC top and integrated aluminum cover heatsink boss to **`75–85%`** of nominal thermal pad thickness (e.g., `2.0 mm` pad → `1.55 mm` gap = `22.5%` compression; maximizes heat transfer without stressing BGA/QFN solder joints).

---

## 3. Fasteners, Clearances, Light-Pipes, Risers & IP65/IP67 Sealing

### 3.1 Fastener & Screw Boss Standard

| Application | Target Fastener | Boss OD / Standoff | Pilot Hole / Insert | PCB / Lid Hole | `F.Cu`/`B.Cu` Keepout | Min. Rear Blind Wall |
|---|---|---|---|---|---|---|
| **PCB → Plastic Base (`PC+ABS`)** | `M2.5 × 6` self-tapping | `Ø5.2 mm` | `Ø2.10 mm × 5.5 mm` deep | PCB NPTH `Ø2.70 mm` | `Ø5.60 mm` | **`≥ 1.2 mm`** *(abs. floor `1.0 mm`)* |
| **Lid → Plastic Base (`PC+ABS`)** | `M3 × 20` countersunk | `Ø8.8 mm` tower | `Ø2.60 mm × 4.2 mm` deep | Lid `Ø3.40 mm` + CSK | `Ø6.80 mm` *(Opsi A `H5/H6`: `Ø8.8 mm`)* | **`≥ 1.5 mm`** *(abs. floor `1.0 mm`)* |
| **IP67 / Frequent-Open Plastic** | `M3` **Heat-Set Brass Insert** | `Ø7.5 mm` | `Ø4.00 mm × 5.0 mm` deep | PCB NPTH `Ø3.20 mm` | `Ø6.50 mm` | **`≥ 1.5 mm`** |
| **PCB → Metal Chassis (`C1/C2`)** | `M3 × 5` + Pem-Stud | `Hex 5.0 mm` | Metric `M3` thread | PCB **`Ø3.20 mm` PTH** *(to `PE/Chassis` via `1 MΩ \|\| 1 nF/3 kV 1808` or direct)* | `Ø6.50 mm` | — |

### 3.2 Mechanical Features & Environmental Sealing
- **Edge Connector Windows:** Add **`+0.40 mm` to `+0.80 mm` clearance per side** on all wall cutouts (`RJ45`, `USB-C`, `Phoenix 3.81 mm`, `DB9`, `SMA`) to guarantee snag-free drop-in assembly.
- **LED Light-Pipes:** Use acrylic/PC light-pipes **`Ø2.0–3.0 mm`** over `0603` SMD LEDs and enforce a **`R = 2.5 mm`** tall-component keepout radius around each LED on `F.Cu`.
- **Switch Risers & Pinholes:** If a switch actuator sits below the cover face, add a BOM pin-header riser (e.g., Opsi A 6-way DIP requires a `~12.4 mm` riser) or design a cover plunger / pinhole (e.g., `Ø2.70 mm` reset pinhole).
- **Trim & IP65/IP67 O-Ring Grooves (`C5b`, `C5c`, `C6`, `C7a-IP55`):**
  - Generate all trim and gasket channels using **true Euclidean offset** in `Build123d` so groove width and wall thickness remain 100% uniform around bends.
  - For **`Ø2.0 mm` silicone cord / O-ring**: mill groove **`2.40 mm` wide × `1.50 mm` deep** → **`25%` compression** and `~87%` gland fill (prevents lid distortion or tearing).
  - **All lid fastening screws MUST sit outside the O-ring loop** to prevent water wicking along threads.
  - Include an **ePTFE / Gore breather membrane (`IP67 vent`)** on outdoor enclosures (`C5c`) to prevent condensation across `-35 °C to +75 °C`.
- **Sticker Recess:** Cut a **`0.30 mm`** recess pocket on the exterior `Lid` surface to protect faceplate sticker edges from peeling or abrasion.

---

## 4. Standardized GSPE Enclosure Families (`147` Products · 4 Ecosystems)

Reuse unified tooling whenever mounting installation is identical; differentiate SKUs via parametric end-plates or front faceplates. Use field-specific enclosures only where OEM cutouts, IP65/IP67 sealing, optics, RF, or thermal ducts demand it.

### 4.1 `Opsi A` — Advantech ADAM-6000/6200/6300 (`22` Products · Portrait Balanced)
- **Enclosure:** **`90.0 × 122.0 × 33.6 mm`** (top/bottom stepped collar `85.6 × 122.0 × 30.6 mm`, cyan DIN-35 clip, hourglass cyan trim ring `4.0 mm` offset).
- **PCB (`Edge.Cuts`):** **`80.4 × 115.6 × 1.6 mm`** sharp-corner rectangle (`(109.80, 42.20)` to `(190.20, 157.80)`), KiCad center **`(150.00, 100.00)`**, `CAD_X = KiCad_X - 150.0`, `CAD_Y = 100.0 - KiCad_Y`.
- **Mounting (`6× M3 Ø3.2 mm`):** `H5/H6` cover screws `(-37, 0)/(+37, 0)` keepout **`Ø8.8 mm`**; `H1..H4` corner standoffs keepout **`Ø6.5 mm`** (`H2` shifted to KiCad `Y = 65.0` to clear RJ45 pins; `H4/J_PE` optional PTH via `1 nF/3 kV 1808 || 1 MΩ`).
- **Z-Height Envelopes:**
  - `F.Cu` Center Raised Deck: `16.6 mm` room → **max component `≤ 15.5 mm`** (fits power relays `G5NB` `10.0 mm`, `PE014` `12.5 mm`, `FTR-LY` `15.0 mm`).
  - `F.Cu` Collar (`Y < 56` / `Y > 144` & near `H5/H6`): `13.6 mm` room → **max `≤ 12.5 mm`** (except `HR911105A` pocket `13.5 mm`).
  - `B.Cu` Underside: `3.0 mm` room, **only `1.2 mm` above 3 floor ribs (`Y = 75, 100, 134 mm`)** → avoid `B.Cu` SMD; trim THT leads `≤ 1.2 mm`.
- **Locked Front/Edge Interfaces:** 6× system LEDs (`Y = 108.50`, `PWR/RUN/ETH/TX/RX/ERR`), 45° Pill Light-Bar (`11.8 × 2.4 mm` diffuser slot), 2×8 ch LEDs (`Y = 73.50/82.50`, `6.0 mm` pitch), 6-way DIP `SW_MODE` (`90°` + **`~12.4 mm` pin-header riser**), reset `SW_RST` (`Ø2.70 mm` pinhole), `J1` RJ45 (`180°`; dual `J1A/J1B` on `62xx/63xx`), `J2` top I/O (`Y = 47.20`, **`rot 180°` → Pin 1 on RIGHT!**), `J3` bottom I/O (`Y = 152.80`, `rot 0°`, `H ≤ 8.6 mm`), `J4` RS-485 3P, `J5` Power 2P.

### 4.2 `C1–C8` — MEGMEET (`71` Products: `4` Unified + `4` Field-Specific)

| Code | Class & Material / IP | Outer Body (`W × H × D mm`) | PCB Target & Z / Mechanical Constraints |
|---|---|---|---|
| **`C1`** | **Unified** DIN Extruded Box<br>Al `6063-T5` (`t=1.8 mm`) + 2 end-plates (`1.5 mm`) | `102.6 × 82.0 × 30.0` | `96.0 × 76.0 × 1.6 mm` (`4× M2.5 Ø2.7 mm`), DIN-35 + 2 ears `Ø4.5 mm`; 10+ SKUs vary only end-plates & optional RFID front cutout; 3 vertical LEDs. |
| **`C2`** | **Unified** Wide Metal Box<br>SPCC `1.2 mm` / Al `1.5 mm`, IP20 | `150.0 × 103.0 × 30.0` | `142.0 × 95.0 × 1.6 mm` (4–6L ENIG, `6× M3`), DIN-35 + wall ears + desktop feet; `3–7× SMA` punch-out; integrated Al cover boss + thermal pad (`75–85%` gap). |
| **`C3`** | **Unified** Slim Slice DIN<br>`PC+ABS` UL94-V0 | `W=12.0` or `22.5 × 100.0 × 72.0` | `92.0 × 62.0 × 1.6 mm` single-sided SMT, **hard cap `Z_F.Cu ≤ 6.0 mm`**; zero-gap side-by-side DIN-35, front PUSH-IN spring-clamp, side backplane bus. |
| **`C4`** | **Unified** Brick DIN Controller<br>`PC+ABS` UL94-V0 + flip lid | `W=60/90/130/180 × 90.0 × 75.0` | Dual-deck Logic + I/O PCB (`H_pcb = 82 mm`), DIN-35 + 4 rear panel screws; width scales parametrically by I/O count (`16..80 pt`). |
| **`C5a`** | **Specific** OEM Embedded DTU (Bare / Potted) | `50.0 × 36.0 × 17.5` *(WiFi potted `65×37×20`)* | 23-pin universal carrier (`45×36` ST / `50×36` GL), 2 diagonal posts; WiFi bare `45.0 × 31.0 mm`. |
| **`C5b`** | **Specific** PV/ESS Data Stick<br>UV PC/ASA, **IP65** | `90.5 × 45.0 × 19.4` *(long `124×43.5×31`)* | 4-pin waterproof bayonet USB-form plug, 1 central dual-color light-pipe, no external antenna. |
| **`C5c`** | **Specific** Vehicle Tbox<br>`PC+ABS` UL94-V0, **IP67** | `130.0 × 120.0 × 35.0` | Heavy-duty `Ø6.5 mm` ears, sealed 14-pin automotive connector, `2× FAKRA`, RFID window, Li-ion bay, O-ring + Gore vent. |
| **`C5d`** | **Specific** Welding DAQ / Gas Flow | Metal IP54 / Inline Al block | Dual 7-seg window + PG13.5 (`380 VAC`); machined Al inline `0.5 MPa` gas block. |
| **`C6`** | **Specific** Panel-Cutout HMI / AIO<br>Die-cast Al / PC+ABS, Front **IP65** | `4.3" / 7" / 10.1" / 15.6" / 22"` | Glass+Glass front, silicone perimeter gasket + rear panel clips; `GK` adds membrane keypad + `Ø22 mm` E-Stop hole. |
| **`C7a`** | **Specific** Book-Style Drive / Servo / PSU | Die-cast Al heatsink + PC+ABS/Steel | Independent air duct, toolless fan, **`MV520` `45°` tilted control terminals** + zero-gap, `MV300B` through-wall heatsink, `MV600Tr/MV810J` IP55. |
| **`C7b`** | **Specific** Elevator Modules (MRL / Bare) | Slim steel / Bare PCB | `CTH-B01` `280×350×100 mm`; `CBB-B` bare PCB `230×80×15 mm`; `Smile100` `153×215.5×44 mm` (IP21); `Smile3000-V` slim STO. |
| **`C8a/b`** | **Specific** Potted Encoder & PCB Linear Motor | Al/SS + Epoxy/PU **IP67** | Hollow-bore/split ring, **component height `≤ 2.5 mm`** (100% MLCC, `0` electrolytic), resin gap `≥ 2.0 mm` around PCB; linear motor TIM `≥ 3 kV`. |

### 4.3 `R1–R5` — Raritan SRC & DX2 (`26` Products: `4` Unified [`20`] + `6` Specific [`6`])

| Code | Class | Outer Body (`mm`) | PCB Size & Stackup | Scope & Key Features |
|---|---|---|---|---|
| **`R1`** | **Unified** | `439.0 × 43.0 × 66.0` (1U Steel) | `220.0 × 54.0 × 1.6` (4L ENIG + Dual PSU) | `SRC-0100/0102/0103/0800/0803` (`5`) |
| **`R2`** | **Unified** | `55.0 × 24.0 × 16.0` (PC+ABS + Magnet) | `49.0 × 20.0 × 1.6` (4L ENIG) | `DX2-T1/T1H1/T2H2/T3H1/WSF/WSC/VBR` (`7`) |
| **`R2-IO`** | **Unified** | `78.0 × 38.0 × 22.0` (PC+ABS + 3.5 mm) | `72.0 × 33.0 × 1.6` (4L ENIG) | `DX2-CC2/D2/D2C6/PD2/PD2C5` (`5`) |
| **`R4-HUB`** | **Unified** | `116.0 × 54.0 × 24.0` (Compact Hub) | `110.0 × 48.0 × 1.6` (4L ENIG) | `DX2-ENVHUB4/REMHUB4/DH2C2` (`3`) |
| **`R3-DP`** | Specific | `68.0 × 34.0 × 22.0` (`2× Ø4 mm` barb) | `62.0 × 29.0 × 1.6` (4L ENIG) | `DX2-T1DP1` (`1`) |
| **`R3-AF`** | Specific | `55×24×16` Pod + Wand `Ø10×65` | `49×20` (4L) + `18×8` Probe (2L) | `DX2-AF1` (`1`) |
| **`R3-PS`** | Specific | `78.0 × 48.0 × 26.0` (Louvered PM) | `72.0 × 42.0 × 1.6` (4L ENIG) | `DX2-PS` (`1`) |
| **`R3-PIR`** | Specific | `62.0 × 38.0 × 28.0` (Fresnel + Tamper) | `56.0 × 33.0 × 1.6` (4L ENIG) | `DX2-PIR` (`1`) |
| **`R5-AMS`** | Specific | `266.7 × 18.0 × 9.0` (6U modular, `44.45 mm/1U`) | `266.7 × 14.0 × 1.6` (4L ENIG) | `AMS-42/45/48/54/B8/B16` (`1`) |
| **`R5-AMT`** | Specific | `Ø14.0 × 4.5` Round Tag + Steel Ring | `Ø11.0 × 1.0` (2L Hard-Gold) | `AMT-5/AMT-100` (`1`) |

### 4.4 `N1–N6` — Schneider / APC NetBotz (`28` Products: `7` Unified [`19`] + `9` Specific [`9`])

| Code | Class | Outer Body (`mm`) | PCB Size & Stackup | Scope & Key Features |
|---|---|---|---|---|
| **`N1-SLIM`** | **Unified** | `431.8 × 43.6 × 59.2` (1U Shallow/0U SPCC 1.2) | `210.0 × 46.0 × 1.6` (4L ENIG) | `NBRK0250A`, `NBPD0150` (`2`) |
| **`N2`** | **Unified** | `244.0 × 140.0 × 91.3` (Wall PC+ABS + Cam Dock) | `175.0 × 108.0 × 1.6` (6L ENIG) | `NBWL0755`, `NBWL0756` (`2`) |
| **`N3`** | **Unified** | `146.0 × 44.0 × 38.0` (0U/1U Steel + Pegs) | `132.0 × 36.0 × 1.6` (4L ENIG) | `NBPD0171`, `NBPD0175` (`2`) |
| **`N4`** | **Unified** | `38.0 × 38.0 × 19.8` (Zigbee `CR2477` + Magnet) | `32.0 × 32.0 × 1.2` (4L ENIG, RF ant keepout) | `NBWS100T`, `NBWS100H` (`2`) |
| **`N5`** | **Unified** | `50.0 × 24.0 × 16.0` (Wired Universal Pod) | `44.0 × 19.0 × 1.6` (4L ENIG) | `AP9335T/TH`, `NBES0301/04/05/06/08` (`7`) |
| **`N6-DOOR`** | **Unified** | `58.0 × 14.0 × 14.0` (Hermetic Reed + Magnet) | `36.0 × 9.0 × 1.2` (2L ENIG) | `NBES0302`, `NBES0303` (`2`) |
| **`N6-HANDLE`** | **Unified** | `155.0 × 36.0 × 45.0` (Die-cast, `25×50` cutout) | `68.0 × 24.0 × 1.6` (4L ENIG) | `NBHN125`, `NBHN1356` (`2`) |
| **`N1-FULL`** | Specific | `432.0 × 43.5 × 178.0` (1U Steel, 4× PoE+ 150 W) | `280.0 × 140.0 × 1.6` (6L) + AC/PSU Board | `NBRK0750` (`1`) |
| **`N2-POD`** | Specific | `146.0 × 135.0 × 38.5` (Airflow Intake Vent) | `124.0 × 108.0 × 1.6` (4L ENIG) | `NBPD0155` (`1`) |
| **`N4-POD`** | Specific | `115.0 × 64.0 × 28.0` (3× AA/AC + 3× RJ45) | `104.0 × 54.0 × 1.6` (4L ENIG) | `NBPD0180` (`1`) |
| **`N5-LCD`** | Specific | `99.0 × 43.0 × 28.0` (Digital LCD + DIP) | `88.0 × 36.0 × 1.6` (4L ENIG) | `AP9520TH` (`1`) |
| **`N6-CAM`** | Specific | `96.5 × 56.0 × 61.4` (1080p PoE + Ball Arm) | `46.0 × 46.0 × 1.6` (6L) + `38×38` CMOS | `NBPD0165` (`1`) |
| **`N6-USB`** | Specific | `26.8 × 20.7 × 8.8` (Welded USB-A Dongle) | `23.0 × 16.5 × 1.2` (4L ENIG) | `NBWC100U` (`1`) |
| **`N6-POE`** | Specific | `140.0 × 65.0 × 38.1` (30 W PoE+ Injector) | `124.0 × 54.0 × 1.6` (2L 2 oz Reinforced) | `NBAC0303` (`1`) |
| **`N6-BEACON`** | Specific | `Ø72.0 × 58.0` (Fresnel Strobe + Piezo) | `Ø56.0 × 1.6` Circular (2L ENIG) | `AP9324` (`1`) |
| **`N6-SMOKE`** | Specific | `Ø108.0 × 46.0` Labyrinth + 1U Steel Bracket | `Ø86.0 × 1.6` Circular (4L ENIG) | `NBES0307` (`1`) |

---

## 5. Required `case.py` Outputs & Hard Gate 4 (`checks.json`)

### 5.1 Mandatory Output Files (`manufacturing/cad/`)
1. **`*.step`:** Complete multi-part B-Rep solid assembly (CNC/mold/SolidWorks/Inventor/Fusion ready).
2. **Separate `*.stl` meshes (units: `mm`, print-bed oriented):** `Base.stl`, `Lid.stl`, plus any sub-parts (`DIN.stl`, `Trim.stl`, `LightPipes.stl`).
3. **Automated Engineering Drawings (`trimesh` + `matplotlib`):**
   - `Multiview.png` — front, top, side, and isometric orthographic projections.
   - `Exploded.png` — exploded assembly and/or cross-section view.
4. **`manufacturing/cad/checks.json`:** Machine-verifiable OpenCASCADE audit report.

### 5.2 Exact `checks.json` Schema
```json
{
  "model": "<product_enclosure_id>",
  "overall_body_mm": [90.0, 122.0, 33.6],
  "pcb_dimensions_mm": [80.4, 115.6, 1.6],
  "estimated_enclosure_mass_g": 0.0,
  "symmetry_and_enclosure_checks": {
    "uniform_offset_ok": true,
    "connector_window_clearances_mm": {},
    "critical_wall_thickness_mm": {}
  },
  "parts": [
    {
      "name": "Base",
      "brep_valid": true,
      "volume_mm3": 0.0,
      "bbox_min_mm": [0.0, 0.0, 0.0],
      "bbox_max_mm": [0.0, 0.0, 0.0],
      "size_mm": [0.0, 0.0, 0.0]
    }
  ],
  "interference_checks": [
    { "pair": "Base vs Lid", "overlap_mm3": 0.0 }
  ]
}
```

### 5.3 Hard Gate 4 Pass Criteria (Non-Negotiable Before Print / Tooling)

| Audit Check | Hard `PASS` Criterion |
|---|---|
| **B-Rep Validity** | **`100%`** solid valid (`is_valid == True` on every part in the `.step` assembly). |
| **Interference Matrix** | **`0.0 mm³`** intersection volume across every part pair (`Base vs Lid`, `Base vs PCB`, `Lid vs Connectors`, `Lid vs Tall Components`, `Screws vs Ribs/PCB`, `Thermal Pad vs Shield`). |
| **Assembly Sweep Check** | Vertical drop/lift sweep (`-Z` PCB + components + THT leads into `Base`; `+Z` `Lid` onto `Base`; axial end-plate slide on `C1`) passes with **zero undercuts** (explicitly verify `45°` tilted terminals on `MV520`). |
| **STL Watertight Integrity** | Every `.stl` is a single closed manifold (`is_watertight == True`), `0` degenerate faces, mesh volume matches B-Rep CAD volume. |
| **Envelope & Mass** | Outer dimensions (`W × H × D`), hosted PCB dimensions, and estimated mass (`g`) explicitly recorded. |

---

## 6. 1:1 Faceplate / Sticker Artwork Standard (`sticker.py`)

When a product uses a polycarbonate faceplate sticker, membrane keypad, or silkscreened front label:

- **Programmatic 1:1 Generation:** Build `manufacturing/cad/sticker.py` from the exact same CAD coordinates as `case.py` using `matplotlib` + `PIL` (and `ezdxf` for laser/silkscreen DXF).
- **Mandatory Dual Outputs:**
  1. `*_Sticker_Artwork.png` — high-resolution preview (**`≥ 200 DPI`**) showing dimensions, cut lines, and material specification for review.
  2. `*_Sticker_Artwork.pdf` (and/or `*.dxf`) — **1:1 scale vector** artwork ready for printing and die-cutting.
- **Hard Rules & Anti-Defect Checks:**
  - **Cutout Alignment (`0.0 mm`):** LED, switch, button, display, and screw cutouts must match `Lid` coordinates exactly and seat inside the **`0.30 mm`** lid recess.
  - **NO PCB Revision Printing:** **NEVER print PCB revision codes (`Rev A`, `Rev B`, `Rev E/F`) on enclosure molds/shells or stickers** whenever the enclosure is shared across PCB revisions (PCB revision belongs exclusively on PCB `F.SilkS`).
  - **`180°` Connector Pinout Verification:** Cross-check every top/bottom terminal label on the sticker against physical PCB connector rotation—a connector rotated **`180°`** (e.g., Opsi A top header `J2`) places **Pin 1 on the RIGHT**, not the left.
  - **Mandatory Content:** Product identity, official logo in native aspect ratio (zero distortion), voltage/current ratings, and S/N or manual QR code.
  - **Standard Print Material:** **Polycarbonate Matte Anti-Glare `0.175 mm` + `3M 467MP` adhesive**.
