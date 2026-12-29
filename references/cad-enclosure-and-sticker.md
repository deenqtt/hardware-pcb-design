# CAD-as-Code Enclosures, Mechanical Contract & 1:1 Stickers

Parametric 3D enclosures (`manufacturing/cad/case.py`) and 1:1 front-panel stickers (`manufacturing/cad/sticker.py`) are 100% code-driven so PCB-to-enclosure alignment stays mathematically locked at **`0.00 mm`** across revisions and passes automated OpenCASCADE interference verification before 3D printing or tooling.

---

## 1. CAD-as-Code Toolchain

Run `python3 scripts/detect_tools.py` and use the interpreter that has the CAD packages (`<cad-python>` below).

| Function | Package | Notes |
|---|---|---|
| **B-Rep solids** | `build123d` or `cadquery` | Use what the project already uses, else what is installed. The API examples here follow `build123d` |
| **Mesh checks and views** | `trimesh` + `matplotlib` | Watertight and volume checks, `Multiview.png`, `Exploded.png` |
| **1:1 sticker and faceplate** | `matplotlib` or `reportlab` + `Pillow`, `ezdxf` | PNG preview of at least 200 DPI, and vector PDF or DXF at 1:1 |
| **2D geometry** | `shapely`, `numpy` | Keepout and clearance polygons |

**One reproducible command:** `<cad-python> manufacturing/cad/case.py` reads the locked dimensions (from `MECHANICAL-CONTRACT.md` constants or the `.kicad_pcb`) and regenerates `.step`, one `.stl` per part, `Multiview.png`, `Exploded.png` and `checks.json`.

Dimensions in this file are starting points for plastic and sheet-metal cases. Check them against the material, the process and the fastener datasheet.

---

## 2. Mechanical Contract SSoT, Datum Transform & Z-Stackup

Every product workspace locks a Single Source of Truth in `MECHANICAL-CONTRACT.md`. All items marked **LOCKED** must maintain **`0.00 mm` parity** between `*.kicad_pcb` and `case.py`.

### 2.1 Mandatory Datum Conversion (`kicad_to_cad`)
- **KiCad 10 Absolute (`F.Cu`, top view):** `+X` right, **`+Y` down**, board center at `(BOARD_CENTER_X, BOARD_CENTER_Y)`.
- **CAD 3D:** board center at `(0.00, 0.00)`, `+X` right, **`+Y` up**, `+Z` toward front/top cover.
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
3. **`Z_PCB_BOT = Z_FLOOR + 3.0 mm` (min):** Underside `B.Cu` clearance. Set the limit for bottom-side parts and trimmed leads from this gap.
4. **`Z_PCB_TOP = Z_PCB_BOT + PCB_THICKNESS`** (`+1.60 mm` nominal).
5. **`Z_INNER_ROOF`:** Must maintain **`≥ 0.80 mm` safety margin** above the tallest `F.Cu` component (including connector/relay/capacitor height tolerances). Separate center vs collar Z caps on stepped covers. Slim cases often allow only a few millimetres above the board, so check this before choosing connectors.
6. **`Z_OUTER_TOP`:** Exterior cover top surface.
7. **Thermal Pad Compression (4G/5G Modem, SoC, Power Buck):** Set gap between RF shield/IC top and integrated aluminum cover heatsink boss to **`75–85%`** of nominal thermal pad thickness (e.g., `2.0 mm` pad → `1.55 mm` gap = `22.5%` compression; maximizes heat transfer without stressing BGA/QFN solder joints).

---

## 3. Fasteners, Clearances, Light-Pipes, Risers & IP65/IP67 Sealing

### 3.1 Fastener & Screw Boss Standard

| Application | Target Fastener | Boss OD / Standoff | Pilot Hole / Insert | PCB / Lid Hole | `F.Cu`/`B.Cu` Keepout | Min. Rear Blind Wall |
|---|---|---|---|---|---|---|
| **PCB → Plastic Base (`PC+ABS`)** | `M2.5 × 6` self-tapping | `Ø5.2 mm` | `Ø2.10 mm × 5.5 mm` deep | PCB NPTH `Ø2.70 mm` | `Ø5.60 mm` | **`≥ 1.2 mm`** *(abs. floor `1.0 mm`)* |
| **Lid → Plastic Base (`PC+ABS`)** | `M3 × 20` countersunk | `Ø8.8 mm` tower | `Ø2.60 mm × 4.2 mm` deep | Lid `Ø3.40 mm` + CSK | `Ø6.80 mm` | **`≥ 1.5 mm`** *(abs. floor `1.0 mm`)* |
| **IP67 / Frequent-Open Plastic** | `M3` **Heat-Set Brass Insert** | `Ø7.5 mm` | `Ø4.00 mm × 5.0 mm` deep | PCB NPTH `Ø3.20 mm` | `Ø6.50 mm` | **`≥ 1.5 mm`** |
| **PCB → Metal Chassis** | `M3 × 5` + Pem-Stud | `Hex 5.0 mm` | Metric `M3` thread | PCB **`Ø3.20 mm` PTH** *(to `PE/Chassis` via `1 MΩ \|\| 1 nF/3 kV 1808` or direct)* | `Ø6.50 mm` | — |

### 3.2 Mechanical Features & Environmental Sealing
- **Edge Connector Windows:** Add **`+0.40 mm` to `+0.80 mm` clearance per side** on all wall cutouts (`RJ45`, `USB-C`, `Phoenix 3.81 mm`, `DB9`, `SMA`) to guarantee snag-free drop-in assembly.
- **LED Light-Pipes:** Use acrylic/PC light-pipes **`Ø2.0–3.0 mm`** over `0603` SMD LEDs and enforce a **`R = 2.5 mm`** tall-component keepout radius around each LED on `F.Cu`.
- **Switch Risers & Pinholes:** If a switch actuator sits below the cover face, add a BOM pin-header riser or design a cover plunger / pinhole (e.g., `Ø2.70 mm` reset pinhole).
- **Trim & IP65/IP67 O-Ring Grooves:**
  - Generate all trim and gasket channels using **true Euclidean offset** so groove width and wall thickness remain 100% uniform around bends.
  - For **`Ø2.0 mm` silicone cord / O-ring**: mill groove **`2.40 mm` wide × `1.50 mm` deep** → **`25%` compression** and `~87%` gland fill (prevents lid distortion or tearing).
  - **All lid fastening screws MUST sit outside the O-ring loop** to prevent water wicking along threads.
  - Include an **ePTFE / Gore breather membrane (`IP67 vent`)** on sealed outdoor enclosures to equalise pressure and limit condensation.
- **Sticker Recess:** Cut a **`0.30 mm`** recess pocket on the exterior `Lid` surface to protect faceplate sticker edges from peeling or abrasion.

---

## 4. Choose the Enclosure

1. **Use the family in the project profile** when there is one.
2. **Off-the-shelf case.** Usually best for small quantities. Take the board outline, holes and height limits from the manufacturer's drawing or STEP file, and record its part number and revision.
3. **Custom printed or machined case.** Best for prototypes and special connectors. Write the parameters below first.
4. **Moulded case.** Only when the quantity pays for the tool. Ask the moulder about draft, wall thickness and gate position.

Fix these before placement: mounting (DIN rail, wall, panel, handheld), outer size, board outline and holes, connector sides and cable bend, height above and below the board, indicators and buttons, heat path, ingress rating, antenna position (no metal around it), and access for service. When several products share a case, vary the end plates or the front label and keep the board datum unchanged.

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
  "overall_body_mm": [0.0, 0.0, 0.0],
  "pcb_dimensions_mm": [0.0, 0.0, 0.0],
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

### 5.3 Gate 4 Pass Criteria (Before Print / Tooling)

| Audit Check | Hard `PASS` Criterion |
|---|---|
| **B-Rep Validity** | **`100%`** solid valid (`is_valid == True` on every part in the `.step` assembly). |
| **Interference Matrix** | **`0.0 mm³`** intersection volume across every part pair (`Base vs Lid`, `Base vs PCB`, `Lid vs Connectors`, `Lid vs Tall Components`, `Screws vs Ribs/PCB`, `Thermal Pad vs Shield`). |
| **Assembly Sweep Check** | Vertical drop/lift sweep (`-Z` PCB + components + THT leads into `Base`; `+Z` `Lid` onto `Base`; axial slide of end plates) passes with **zero undercuts** (check tilted terminals and latches explicitly). |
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
  - **`180°` Connector Pinout Verification:** Cross-check every top/bottom terminal label on the sticker against physical PCB connector rotation—a connector rotated **`180°`** places **Pin 1 on the RIGHT**, not the left.
  - **Mandatory Content:** Product identity, official logo in native aspect ratio (zero distortion), voltage/current ratings, and S/N or manual QR code.
  - **Common print material:** **Polycarbonate Matte Anti-Glare `0.175 mm` + `3M 467MP` adhesive**.
