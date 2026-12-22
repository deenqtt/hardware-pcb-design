# Placement Optimization (Phase 2)

Complements section 5 of `pcb-stackup-routing-si-pi.md` (tiers, hot loop, crystal, QFN). This file covers floorplanning, the top/bottom decision, isolators, and how to prove a placement is good.
Tags: **[S]** = stated by the source listed at the end. **[H]** = house choice, no published number found.

## 1. Order of work

1. Lock mechanics: outline, holes, connectors, LEDs, switches.
2. Draw voltage domains first (host, field, PE). Place the isolation corridor before any part. Fixed parts decide the domain shape: a front-panel LED driven by the host forces host copper there.
3. Put barrier parts (isolators, isolated DC-DC, Y-cap) across the corridor, then work outward on both sides.
4. Place current loops: TVS return, buck input loop, driver supply loop. Small loops come before tidy rows.
5. Place clocks and PHY by trace budget. Check with pad-to-pad distance, not body distance.
6. Place decoupling per pin, then the remaining resistors.
7. Measure (section 5), improve, measure again. Aligned rows are a result, not the goal.

## 2. Top or bottom

Default is single-sided. Use both sides only when top fill is too high (above about 65-70 % [H]) or a loop gets shorter. At JLCPCB, double-sided is Standard PCBA only, with rails and fiducials [S1].

| Top (`F.Cu`), reflowed last | Bottom (`B.Cu`), hangs during second reflow |
| :--- | :--- |
| Connectors, inductors, electrolytics, DC-DC modules, large TVS, all heavy parts [S2] | 0603/0805 R and C, SOD-123, SOT-23, small TSSOP: light parts only |
| Every part of a buck hot loop (IC, input ceramics, boot cap, inductor) | Pull-ups, dividers for slow signals, LED resistors, shift registers |
| Exposed-pad ICs | Nothing under them: `B.Cu` there is the heat spreader [S4][S5] |
| Crystal, 50 MHz oscillator, PHY, RMII, MDI | Nothing under crystal, magnetics, isolators, antenna |
| Decoupling for fast ICs | Bulk caps, or 100 nF only if no top space is left |

- Sources disagree on which side takes heavy parts. The practical answer: heavy parts go on the side reflowed last. Ask the assembler to run the light side first [S2].
- Decoupling on the opposite side: allowed with its own via pair. Never share a via with the IC pin on the other side [S3].
- Bottom parts need the enclosure floor clearance, including ribs. Check every part height.
- Keep bottom SMD at least 3 mm from hand-soldered through-hole pads [H].
- Do not put bottom parts where they cut the pour that serves as heat spreader or return path.

Use the selected assembler's spacing matrix and measurement definitions. Examples from the [JLCPCB recommendations](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components) are 0.18 mm for 0603–0603, 0.40 mm for 0805–SOT and 1.00 mm for 0603–QFN. Courtyard gap metrics are review hints. See the [placement evidence checklist](design-evidence.md#gate-2--placement-for-manufacturing-and-service) for enclosure, tooling, inspection, thermal and electrical checks.

## 3. Isolation

- No trace, via, pad or plane under an isolator on **any** layer [S4]. A bottom resistor under an isolator breaks the barrier.
- The gap must hold between all copper of both domains, on both sides, pads included. Check top pads against bottom pads too.
- ISO121x: C_IN and R_SENSE next to the IC. The R_THR pin on the terminal side stays at least 4 mm from the IC pins and from C_IN/R_SENSE pins, against surge flashover. SUB pins stay unconnected [S6].
- Host-driven LEDs and switches in a field zone need the same gap.
- Keep the corridor short. Every mm of parallel plane edge adds barrier capacitance.

## 4. Signal, power, heat

- TVS: terminal pin, then TVS, then the rest. The TVS ground pad reaches the surge return without passing the circuit ground.
- Cables are antennas. Prefer all connectors on one edge [S7]. If the housing fixes them on two edges, keep the switch node, inductor and clocks away from both and tie shield/PE at one place.
- Buck: C_IN straight across VIN/GND, C_BOOT at BOOT/SW, FB divider at the FB pin and away from SW, VOUT sense from the output capacitor [S8].
- Second regulator goes near its load, not beside the first one.
- Heat: spread hot parts (drivers, buck, LDO, PHY). Keep electrolytics, crystals and Y-caps away from them. For drivers with exposed pads, reserve top and bottom copper before placing passives.
- 1 oz copper costs about 0.5 mOhm per square: place high-current parts so the path is short and wide, sense where the load branches off.
- PHY: no metal under magnetics; 49.9 ohm resistors near the PHY; centre-tap capacitors at the transformer. Circuit and chassis ground do not overlap; the capacitor between them is 1206 or larger [S9].
- RMII: put the PHY on the MCU side that carries the ETH pins.

## 5. Gate 2 measurements

Do not judge by eye. Script these from the board file and report numbers:

| Check | Pass |
| :--- | :--- |
| Fixed parts against the mechanical contract | 0.00 mm |
| Courtyard overlaps per side, and to edge and holes | 0 |
| Smallest pad gap between domains, all layers | at least the isolation rule |
| Bottom parts under isolators, magnetics, crystals, exposed pads | 0 |
| Height against the envelope, top and bottom | all pass |
| Decoupling: pad centre to IC pin | target 2-3 mm, list every one above 4 mm |
| Buck input loop, FB, BOOT, crystal, TVS distance | listed against the datasheet |
| Clock/RMII/MDI Manhattan distance | within the timing budget |
| Pin **order** between facing parts (PHY-MCU, PHY-jack, isolator-driver) | same order, or a pair/pin swap decided now |
| Straight line of each clock and MDI net | crosses no foreign pad; ESD part lies on the line |
| Straddling pads against the no-copper band | 0 pads inside the band |
| Total ratsnest length (MST) | lower than the previous iteration |
| Netlist parity | all parts, all nets |

Tidy gate (owner feedback): small parts >= 3 mm from the board edge, no 45 degree parts, 0.35 mm courtyard gap where it costs < 5 mm of wire, rows on shared centre lines, LED/DIP resistors in rows on the bottom behind their part, a reserved logo area. A pure wire-length optimiser gives a crowded, untidy board.

Distances alone passed on a board whose MDI order was reversed and whose clock crossed the PHY. An auto-MDIX PHY allows a TX/RX pair swap; keep P/N polarity. A front-panel LED inside the field zone must be powered from the field side.

## 6. Assembly markings (owner rule, mandatory)

Tool: `scripts/silk_refdes.py` places and measures, `scripts/test_silk_refdes.py` guards it. All rules below are checked on the real letter shapes.

- Every fitted part is locatable on the assembly drawing. Keep required references, pin 1, polarity and service markings visible after assembly. Set text size and clearance from the selected fab profile. Explicitly record drawing locations for optional references omitted from silk.
- **Two codes must not read as one.** "No overlap" is not enough: `H5` and `C410` 0.27 mm apart read as `H5C410`. On one reading line keep 0.8 of the text height between codes.
- **Ownership is judged by position, not by the closest edge only.** Text that touches the corner of its own part but is centred beside another part belongs, for the reader, to the other part.
- **Equal parts in a row share one label pattern** (side, angle, offset). If the row does not fit at the preferred size, the whole row takes the floor size, never single members. Every exception is listed.
- Text reads from the bottom or from the right, seen from the side it is on. On the back that is 0 and 270 degrees in KiCad, not 90.
- Order of space: polarity and pin 1, reference, function name. A function name that pushes a reference or a critical part away is dropped.
- **Function names need a source.** Pin names are matched to the net of the pad, never to the position: square pads of two connectors can be at opposite ends. Unknown pinout, ON direction, rating or mode table: do not print, ask. A connector is labelled completely or not at all.
- Repeat after routing (vias) and check the final plot.

## 6b. Revision of an accepted placement

Use `scripts/layout.py --mode full` (details in `layout-automation.md`): it produces A (input), B (text only, physical
data of A, checked by `board_diff.py`) and C (logged moves from B), measures all three the same way and keeps C only
when it is valid and better. The steps below are what it automates.


1. Freeze a baseline: board, pictures, gate output, copy of the tools.
2. Check each review finding against CAD data. Mark it confirmed, not confirmed, or not testable. A finding is input, not an order.
3. **Text only first.** `placement_audit.py BASE --against NEW` must show 0 parts moved. What still fails is the list of real placement conflicts.
4. Move only parts on that list, or parts that block a label row. Move the slow or uncritical part of a pair, not the clock, feedback, decoupling or TVS part.
5. A move may lengthen the connections of that part by 0.5 mm at most and may not reduce its spacing. Do not run a full re-placement: on the reference board it moved 177 parts, left the median gap unchanged and doubled the distance of a VREF capacitor.
6. **Compare every connection, not only pass/fail.** A gate with a limit of 7 mm passed a feedback resistor that went from 1.9 to 6.2 mm. Read the `electrical` list and explain each line.
7. Run the tools twice. The second run moves nothing.
8. Turn every finding that the tools missed into a general check plus a case in `test_silk_refdes.py`.

Reserve label room during placement: one free text rectangle (2.9 x 1.0 mm for 0603) beside each small part, a 1.1 mm line along each row, vertical pitch or side gap for resistor arrays (3.6 mm pitch worked). Taking the room of a neighbour costs more than lacking room.

Density: use `density.py` (per side, per layer, 5/10/20 mm windows, `pinch` = crowding, cause per window). It sets the inspection order. A dense window of connectors and ICs is normal; fixed parts and outline set the lower limit. If the owner still wants more air, the honest options are smaller packages, more parts on the back, fewer functions or a larger board.

## 7. Panel, rails, fiducials

| Term | What it is |
| :--- | :--- |
| Panel (array) | One or more boards in a larger frame, so the machine handles them as one piece |
| Edge rail (tooling strip, waste edge) | Extra strip beside the board. The conveyor clamps it. It is broken off after assembly |
| Mouse bites (stamp holes, tab routing) | Small bridges with a row of holes, 5-8 holes of 0.60 mm, 0.35-0.4 mm web [S10]. Leaves a rough edge. For irregular outlines |
| V-cut | Groove on both sides. Straight cuts only, end to end, copper 0.4 mm or more from the centre line [S11]. For rectangular boards |
| Fiducial | Bare copper dot 1 mm, mask opening 2 mm. The camera aligns on it. 3 per side, centre at least 3.85 mm from the edge [S12], house value 5 mm |

- Put rails on the edges **without** connector overhang. A connector that sticks out blocks the rail and the V-cut.
- Two-sided assembly at JLCPCB needs rails and fiducials. JLCPCB adds rail fiducials and tooling holes when it makes the panel.
- Depaneling bends the board and cracks ceramic capacitors. Keep them at least 3 mm from a break line [H], long side parallel to it [S13]. Stress rank, low to high: push-back, slit, V-groove, perforation [S14].

## 8. What can be judged at placement

| Subject | At Gate 2 | Only after routing |
| :--- | :--- | :--- |
| Thermal | Loss per part, distance hot part to electrolytic/crystal, free copper area reserved | Copper area, thermal vias; then a bench measurement |
| Signal | Length against critical length and timing budget, pin order, plane under the path, stackup width for the impedance | Real length, skew, via count, return path |
| Assembly | Labels, spacing, polarity, fiducials, height, rails | Label check again because of vias |

Report each as "placement OK, final after routing". Never report a final pass at Gate 2.

Render both sides, look at them, and show the owner before routing.

## Sources

- S1 JLCPCB PCB assembly capabilities; "Minimum Spacing for SMD Components" (updated 2026-09-09)
- S2 circuitnet.com expert panel 40036 "Double sided SMT"; Altium "Best design practices for double-sided PCB". No weight limit per pad area is given by either.
- S3 learnemc.com "Decoupling for boards with widely spaced planes"
- S4 TI SLLA284G 4.3 (isolators); S5 TI SLVSAW5D 8.2 (DRV8803 heat sinking)
- S6 TI SLLSEY7G 8.4.1; S7 learnemc.com "PCB layout"
- S8 TI SNVSC73B 9.5.1 (LMR38010); S9 TI SNLS505H 9.2.2.2.4 and 9.4.1.3 (DP83822)
- S10 jlcpcb.com/blog/mouse-bite-panelization-guide; S11 jlcpcb.com/blog/v-cut-panelization-standards; S12 JLCPCB SMT fiducial minimum (via search summary, recheck before order)
- S13 Murata "Layout helps prevent chip MLCC from cracking", TDK FAQ capacitors-0089; S14 Kyocera MLCC handling, mounting-02
