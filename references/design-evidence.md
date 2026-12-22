# Design evidence from requirements to assembly

Read the sections for the current phase. Record each check against the board and BOM revision it covers, with its method, required threshold, result and evidence path. Keep bench checks `PENDING` until measured.

## Gate 0 and Gate 1 · Research and schematic

- Record the intended use and testable requirement IDs, worst input voltage and transients, load and startup conditions, temperature, interfaces, enclosure, assembly process and service needs. Record open questions and assumptions with the decisions they affect. Leave the affected release check pending until those inputs are resolved.
- Make a power tree and an interface table. Capture voltage min/nominal/max, current, input or output direction, logic thresholds, reference ground, and behaviour at boot or when one side loses power. Include the connector mating view.
- For each critical function, cite the manufacturer datasheet revision, page or table for the **exact orderable MPN** and package. Compare plausible candidates that meet the function. Choose using electrical margin, part count, cost at the intended quantity, procurement, thermal performance, board area and assembly. Check effective capacitance under bias, temperature and tolerance where stability or timing depends on it. Use the relevant datasheet ranges for operating conditions and state the assumptions behind each calculation.
- Create `pin-map.csv` with `requirement,ref,mpn,datasheet_location,pin_name,symbol_pin,footprint_pad,expected_net,domain`. Cross-check exact pin and package views independently against the schematic and PCB library. Verify rails, ground, pin 1, polarity, exposed pads, NC pins and connector order. Compare the reviewed pin map to the exported netlist by reference and pin. Save the reviewed map, netlist and any mismatch report.
- Keep circuits readable in the PDF. Wire local protection, feedback and decoupling so the path is traceable. Use sheet ports, buses and scoped names at logical boundaries. Review the PDF for text clashes, run ERC and resolve findings. Wire and junction counts are review hints.
- Keep the calculations beside the requirements. Record inputs, units, formula, worst-case result, allowed range, margin and test. A calculation option without a valid standard component value leaves the choice open. [TI I²C pull-up sizing](https://www.ti.com/lit/an/slva689a/slva689a.pdf)

From the schematic project directory, export the XML netlist and point the checker to the installed skill. Use the exact KiCad net name, including its sheet path when applicable. Add an `MPN` schematic field for components with an orderable part number in the reviewed map.

```bash
kicad-cli sch export netlist --format kicadxml -o board.xml board.kicad_sch
python3 /path/to/hardware-pcb-design/scripts/pin_map.py board.xml pin-map.csv
```

The checker compares `ref`, `symbol_pin`, `expected_net` and any supplied `mpn`. Confirm pad names, geometry, datasheet accuracy and variant coverage in the corresponding library and PCB review.

For mains, high energy or safety functions, identify the hazards, anticipated faults, working and transient conditions, accessible parts, insulation construction and relevant product standard. Use project-specific clearance and creepage requirements from the reviewed safety analysis. Verify paths in the assembled geometry and document which checks require qualified review or laboratory evidence. Internal presets are starting points. [IEC insulation coordination](https://webstore.iec.ch/en/publication/107319)

## Gate 2 · Placement for manufacturing and service

Fix the mechanical datum, mounting points, connectors, indicators and user access first. Mark mechanical volumes and electrical domains before placing the power stage, decoupling, ESD protection, clocks and sensitive circuits. Reserve routing, return paths, thermal paths and probing space. Reject candidates that violate the applicable electrical, safety, mechanical or assembly limits. Compare viable candidates using measured margins and tooling access. Use density and courtyard gap to find areas to inspect. Review tolerances and part spacing with the assembler's measurement definitions.

| Check | Evidence |
| --- | --- |
| Pick and place | Same revision and variant in BOM, CPL, paste layers and assembly package. Review centroids, rotation, sides, clearances and assembler preview. |
| Consistency | Compare repeated channels, connector pin order and part orientations across views. Record differences driven by circuit constraints. |
| Visual inspection | Show both sides, markings and the inspection method for hidden joints. |
| IC replacement | Verify target IC access with the intended nozzle, tweezers, shields and neighbouring parts installed. |
| Hand solder | Check tip and solder access, tooling clearance and assembly sequence. |
| Channel identification | Match position and number to the netlist and verify from the operator side with connectors installed. |
| Function identification | Cross-check port, LED, switch and test labels with requirements and pin or net assignments. |
| IC pin 1 | Compare package diagram, pad number, visible orientation mark and CPL preview. |
| Polarity | Compare part markings, electrical pad assignment, PCB mark and CPL preview. |
| Multimeter access | Document test and reference points, actual probe footprint and risk of bridging nearby metal. |
| Connector access | Check plug insertion and removal, latch access, cable bend and tool space. |
| Enclosure | Review tolerances and interference with valid 3D geometry, solder protrusion, screws and cable motion. Confirm physical fit. |
| Thermal management | Review losses, layout thermal paths, ambient and duty. Validate under the specified load and enclosure conditions. |
| EMI/EMC | Review current loops, return paths, shielding and paths from the external connectors. Test the relevant cable and enclosure configurations. |
| Electrical safety | Track safety requirements and verify physical separation and protective features in the intended assembly. |

Layout reports are candidate evidence. Model file presence is an inventory check. Height, access, fit, orientation, thermal and EMC each require their own evidence.

## Gate 2 through Gate 5 · Silkscreen and the assembly drawing

Record a profile for the selected fab and assembly service, with its source link, date, process and limits for height, stroke, clearance and applicable edge, mask, hole and body spacing. For example, [JLCPCB's capability table](https://jlcpcb.com/capabilities/pcb-capabilities) lists 1.0 mm text height, at least 0.15 mm stroke and 0.15 mm pad-to-silk. [Eurocircuits' legend guide](https://www.eurocircuits.com/technical-guidelines/pcb-design-guidelines/legend-print/) gives different distances by edge process and additional rules for [assembly](https://www.eurocircuits.com/newsletter/best-practices-for-legend-print/). Apply the selected vendor's rules in KiCad and the label configuration. Script defaults are layout heuristics.

On the board, prioritise connector function, channel numbers, expected terminals, test points, pin 1, polarity and references used for assembly or service. Leave space where these labels must stay visible after installation. Use consistent reading direction by operator view. Keep ownership unambiguous, especially when neighbouring parts share a footprint. Label repeated channels with a block title and aligned channel numbers when it improves readability.

Make every fitted reference locatable on the top or bottom assembly drawing for that revision and variant, including manually fitted parts. Default to visible references on the board. For optional references in a dense block, explicitly record their drawing locations before omitting them from silk. Verify the drawing outside the script. The script reports declared locations and checks labels that actually print.

```json
{
  "rules": {"floor": [1.0, 0.15], "gap_item": 0.15},
  "silkscreen": {
    "assembly_drawing": "out/assembly-top.pdf",
    "omit_refdes": {"R31": "grid C2, bank 1, position 3"}
  },
  "functions": [
    {"ref": "J1", "pad": "1", "net": "^VIN$", "text": "VIN", "source": "REQ-POWER-01"}
  ]
}
```

Treat this example as a partial project profile. Set each applicable constraint using the actual fab, process and footprint geometry.

Enable the applicable KiCad silk DRC checks and resolve findings. Review the **actual release Gerbers** with silk, mask, drill and outline overlaid, both sides at 1:1. Compare the before and after plots when subtracting solder mask and check the fab CAM preview when available. Check faces with the installed parts, plug and hardware in place. Acceptance requires every fitted reference locatable in the assembly drawing, every required marking correctly owned and readable, zero overlapping or ambiguous printed labels, and zero required marks lost to clipping or coverage. Compare polarity and pin 1 against the exact package and CPL. Validate the smallest text and marks on the first article. [KiCad Gerber Viewer](https://docs.kicad.org/10.0/en/gerbview/gerbview.html)
