# Layout Automation: Modes, Classification, Density, Refine, Self-Review

Tools in `scripts/`. All of them work on any KiCad 10 board and use no reference number, coordinate or board size of a
project. Project facts (function labels, keepouts, class overrides) go into a JSON config with a stated reason.
Tags: **[S]** sourced, **[H]** house value, calibrated on one 4-layer industrial I/O board (Rev A of a 12 DI / 6 DO unit).

| Tool | Job |
| :--- | :--- |
| `layout.py` | Entry point. Modes `review`, `label`, `placement`, `full`; A/B/C versions, self-review, renders, heat maps, report |
| `classify.py` | Function and mobility class of every part, with the evidence and a `certain` flag |
| `density.py` | Local density per side and layer at 5/10/20 mm windows; crowded windows with a cause |
| `placement_refine.py` | Small logged moves of movable parts that fix a measured problem |
| `silk_refdes.py` | Label engine and the independent label measurement |
| `board_diff.py` | What changed between two versions, by origin; enforces the mode limits |
| `placement_audit.py` | Older audit: spacing list, parts without 3D model, connections that got longer |
| `test_silk_refdes.py`, `test_layout.py` | Regression tests on synthetic boards (no project data) |

## 1. Modes and their limits

| Mode | May change | Checked by | A result that breaks the limit |
| :--- | :--- | :--- | :--- |
| `review` | nothing | `board_diff.enforce(..., "review")` | not written |
| `label` | reference text position, angle, size, visibility; texts in group `silk-functions` | `enforce(..., "label")` | REJECTED, A stays |
| `placement` | the above, part position and angle; side only with `allow_side` | `enforce(..., "placement")` + reason per move | REJECTED, input stays |
| `full` | A = input, B = `label` from A, C = `placement` from B | all of the above | result is B, or A |

- Use a separate `--out` directory. The pipeline rejects an output directory that contains an input file or alias.
- Boards with tracks or vias support `review` and `label`. The physical modes `placement`, `full`, `rebalance` and `grow` require an unrouted board.
- `board_diff.py` matches parts by schematic path, then reference + footprint, then footprint + value + pad nets. Parts
  without a path (fiducials, holes) can no longer swap identity (seen: a fiducial "moved" 105 mm).
- Pad properties are compared in the footprint's local frame. Differences reported as `pad_geometry` are rejected in all modes.
- Every mode runs itself a second time on its own result. A stable result changes nothing (`second_run` = 0).

## 2. Component classification (`classify.py`)

Evidence, strongest first: lock flag and mounting geometry; net class of the pads (plane classes ignored); pin names
(netlist `pinfunction`, or KiCad net names `Net-(U1-FB)`); what the part is wired to; value; footprint library. The
prefix is a hint only.

| Mobility | Typical members | Refine may |
| :--- | :--- | :--- |
| LOCKED | lock flag, holes, fiducials, connectors/switches at the outline | never move |
| CRITICAL | crystal and its capacitors, decoupling at an IC, FB/RT/COMP parts, boot capacitor, switch-node L/D, parts on controlled-impedance classes, ICs with 16+ pads | never move (a person decides) |
| RESTRICTED | protection (TVS, fuse), bulk, shunt, enable divider, supply clamp, small ICs, **unknown** | 0.5 mm, wire slack 0.3 mm |
| PREFERRED_POSITION | test points, LEDs and switches that are not locked | 1.0 mm, slack 0.5 mm |
| FLEXIBLE | pull resistors, LED resistors, slow RC parts, small-signal transistors | 2.0 mm, slack 1.0 mm |

A role found only by absence of evidence (`certain: false`) halves the slack. A part with no nets is RESTRICTED.
Pitfalls found on the reference board: a user net named `DIP1_SW` is not a switch node; class `PLANE_PWR` says nothing
about the part on it; an SRV05 array is protection. Overrides: `{"classes": {"U7": {"mobility": "FLEXIBLE", "reason": "..."}}}`.

## 3. Density (`density.py`)

Rasters at 0.1 mm per side, so overlaps count once: `courtyard`, `body`, `pad`, `text` (real glyph polygons), `pinch`
(area within `gap` of two different courtyards), and a distance field of free space.

- Courtyard cover measures part **size**, not crowding: one RJ45 fills a 10 mm window. Crowding is `pinch`. Hot windows
  are ranked by pinch and text, never by cover alone.
- Thresholds are calibrated on the board: crowded = above max(floor, the board's own 90th percentile). Floors 0.04
  pinch and 0.10 text are [H].
- Cause by mobility share of the courtyard area in the window: `mechanical` (LOCKED >= 50 %), `electrical`
  (CRITICAL >= 50 %), `placement` (movable >= 40 % and a free circle of 1.5 mm radius within 5 mm), `labeling` (text hot,
  parts not), else `mixed`. Only `placement` windows feed the refine step.
- Heat map: `--map`, bottom mirrored as seen from below, boxes coloured by cause.

## 4. Placement refine (`placement_refine.py`)

**Trigger** (per part): courtyard gap < 0.25 mm; or < 0.5 mm inside a `placement` window; or a label failure that names
the part (also as the "reads as" competitor). **Fix rule**: the move must remove its trigger: gap +0.1 mm, fewer
neighbours closer than 0.5 mm, a label slot gained, or (label trigger) the two bodies 0.1 mm further apart.
Shorter wire is welcome but never the reason for a move: otherwise refine turns into a wire optimiser and moves parts
that had no problem (seen in the first trial).

**Hard rules**: mobility, reach, no rotation, no side change; courtyard overlap area never grows (touching, gap 0,
is no licence to overlap) and no neighbour gap below min(old, 0.15 mm); edge distance min(old, 3.0 mm); other-side through-hole pads min(old, 1.0 mm); washers; config
keepouts (intrusion area may not grow); track keepout rule areas (pad copper area inside may not grow, no pad path
crosses: isolation; the pad centre alone is not enough);
per-net Manhattan MST growth <= slack, sum <= 1.5 mm; a neighbour keeps its last free label slot.

**Objective** (lower is better; each term about 0..1 so no unit dominates):

| Term | Formula | Weight | Why this weight |
| :--- | :--- | :--- | :--- |
| gap | (want - min(gap, want)) / want | 3.0 | assembly and rework room is the reason refine exists |
| tight | neighbours closer than want / 4 | 1.0 | crowding around a part, not only its worst gap |
| label | no free slot (+1 per neighbour losing its last) | 2.0 | a missing label is a hard failure later |
| move | distance / reach | 0.5 | every move must pay for itself; equal quality keeps the old place |
| link | max(0, wire growth) / slack | 1.0 | growth inside slack is allowed but costs |

A candidate is taken when it lowers the objective by 0.3 and passes the fix rule. The weights are [H]: chosen so a
0.25 mm gap gain (score -1.5) beats a 0.25 mm move (+0.06) and 0.5 mm of extra wire on a 1.0 mm slack (+0.5).

**Operations**: `single` (one part, translation), `respace` (a row of equal FLEXIBLE parts gets one uniform pitch,
centred; members never move alone, rows stay rows). Deterministic order; at most 2 moves per part; never back to a
visited place. `layout.py` repeats refine + label + measure up to 3 rounds and keeps the **best valid** round, not the
last one. C is kept only when the mode and review checks pass, no hard label failure category worsens,
and the metrics improve. The ranking compares gaps below 0.10 mm and 0.25 mm, placement pinch, hard label failure
counts and then label pattern. These rank candidates. Use the [placement evidence checklist](design-evidence.md)
for release, including the selected assembler's spacing definitions, physical tool access and enclosure CAD.

Label mode repeats itself until a run moves nothing (at most 3 runs), follows every run that is not worse and stops at
the first worse one. (An equal run that was dropped made each later run start from the same place: never converged.) Reason: in a dense
corner two equal-cost answers can alternate (seen: two labels 0.95 mm apart swapping on the second run).

**Limits**: bounding boxes for courtyards (fine for chips, coarse for odd shapes); no rotation; label room is
approximated by 8 slots; the label engine runs after each round, not per candidate; density cause is a share rule,
not a proof. A refine that finds nothing is a valid answer: it means the remaining density is electrical or mechanical.

## 5. Label engine additions (`silk_refdes.py`)

- **Existing position is a candidate**; every other candidate pays `stay` 0.5. Equal quality keeps the old label.
- **Fallback size** candidates (floor 0.8 / 0.15 mm) always exist and pay `small_cost` 4.0. They win only when every
  preferred-size place conflicts; each use is listed in `floor_size`. Font is never the first fix. Calibration on the
  reference board: cost 1.5 gave 11 floor labels and 1 merged pair; 4.0 gave 10 and 0 merged; 99 (old behaviour,
  floor only when nothing else exists) gave 8 floor labels, 1 merged pair and one more ambiguous label.
- **Row intruder**: a label between two neighbouring labels of a line of equal parts reads as a member of that line
  (seen: a diode label in a resistor column). Detection uses projection overlap of 50 %, not centre distance, and line
  pairs of equal aligned parts, not the row grouping (a part taken by a longer row still forms a visual column).
- **Blocks**: parallel rows of equal parts within 10 mm share the text angle (`block_mixed` in the measurement).
- **Mask opening** is part of the pad obstacle. **Pin labels** must sit nearest to their own pad (`pin_label`).
- Set `rules.floor` and other limits from the fab profile. To omit optional references, set `silkscreen.assembly_drawing`
  and map each omitted reference to its location in `silkscreen.omit_refdes`. Review the actual drawing and final Gerbers.
  The source-board check reports missing configured function labels and records claimed assembly drawing locations.
- Measurement adds `intruder`, `pin_label`, `block_mixed`, `min_text_gap`, `min_text_to_item`.

## 6. Self-review (`layout.py`)

Answered from measurements, each as PASS / WARN / FAIL / NOT VERIFIED with evidence: crowded windows by cause; merged
codes; readable references; ambiguous or intruder labels; reading direction and block angle; row patterns; function
labels against pads and nets; polarity / pin-1 silk present; height (NOT VERIFIED without 3D model); for B and C also:
reason per moved part, no layer transition, no rotation, netlist/footprints/outline/copper unchanged, wire (MST) within
0.5 %, pinch p90/max not worse per side, smallest gap not smaller, no new courtyard overlap, no new pad copper in an
isolation rule area. Then still run DRC and the project gate on B and C: they found the two bugs above that the
tool's own checks missed at the time. Renders with identical settings for A/B/C: 2D both
sides, silkscreen only, components only, 3D with `--3d`. Pictures support the measurements, never replace them.

## 7. Test map

| Test | Guards |
| :--- | :--- |
| T13 / T14 | label mode moves no part; a side change is a violation |
| T15 | no netlist change; a changed pad net is seen |
| T16 / T22 | a sparse, good board stays untouched |
| T17 | bottom labels mirrored and readable from the bottom |
| T18 | pin labels at their pads; a swap is caught |
| T19 | no function text without source and matching net |
| T20 | second run of label and refine changes nothing |
| T21 / T25 | dense pair gets air; pinch max not worse anywhere |
| T23 / T33 | one pattern per row, one angle per block |
| T24 | decoupling, crystal and its capacitor stay |
| T26 | font floor kept |
| T27 | row intruder caught and fixed |
| T28 | keepout intrusion never grows |
| T29 | edge limit for parts and labels |
| T30 | nothing to gain: result is B, not C |
| T31 | missing 3D model reported |
| T32 | no netlist: conservative classes |
| T34 | wire gain alone moves nothing |
| T35 | no oscillation, max moves per part |
| T36-T40 | identity without path; name pitfalls; side flag; rows move as rows; one big part is not crowding |
| T41 | a part touching its neighbour may not move into it (found on the reference board by DRC) |
| T42 | pad copper never enters an isolation rule area further (found on the reference board by Gate 2) |
| T43 | bidirectional TVS (suffix CA, "Bidirectional" footprint) needs no polarity mark; unidirectional still does |
| T44 | `${KIPRJMOD}` models resolve from the project folder when versions are written elsewhere |

## 8. When the label engine finds no place

Proven on the reference board: for four labels no free, unambiguous place exists within reach, not even after moving one
neighbouring label (exhaustive 0.05 mm search with the same spacing rules as the measurement), and no valid move of the
parts within their class limits. Then:

1. Say so with that evidence; do not shrink below the fab floor or hide the label.
2. Ship an assembly drawing: `kicad-cli pcb export svg --layers F.Fab,Edge.Cuts --fit-page-to-board` (bottom with
   `B.Fab --mirror`), converted to PDF. Every footprint needs `${REFERENCE}` on its Fab layer, inside its own body.
3. A part that the owner allows to move gets a class override with a reason in the config (`classes`).

## 9. Checks found by this tool's first real use

- Polarity: explicit evidence only (`nonpolar()`): bidirectional TVS by footprint name or CA suffix.
- Versions in another folder: `layout.run` sets `KIPRJMOD` to the project folder and links project model folders into
  `out`, so checks and renders see the project's own 3D models.
- Pads inside an isolation rule area: reported by area (`pads_in_rule_area`), a fiducial counts too (a floating copper
  island inside the band shortens creepage once tracks run beside it).

## 10. Too dense overall: side balance (`rebalance.py`) and board growth (`grow.py`)

Modes `layout.py --mode rebalance` (version **D**) and `--mode grow` (version **E** = D plus growth). Both then run
labels and the refine rounds, and are judged against the input like C.

**First measure what can move.** On the reference board the crowded side had 56.5 % courtyard cover. Of that, locked
parts were 24 %, large RESTRICTED/CRITICAL parts 27 %, and all 72 movable small parts only 5.8 %. Moving every one of
them would end at 51.5 %. Side balance relieves local crowding; only growth lowers overall cover. `rebalance` reports
this every time (`potential_if_all_candidates_moved`, `grow_needed`), so the decision rests on numbers.

`rebalance.py`:
- candidates: allowed classes (FLEXIBLE), SMD, known package height <= target side limit (`rebalance.max_height`),
  never LED / switch / test point / connector / crystal
- target side, strictly: gap >= 0.25 mm, no overlap, through-hole 1.0 mm, washers, edge, that side's keepouts,
  isolation bands, per-net wire slack
- logs refusals by reason
- cover is a 0.1 mm raster per side, the same measure as `density.py`

`grow.py`:
- scale s = sqrt(cover / target)
- outline and zones scaled about the centre; an isolation band only gets wider
- connectors and switches near an edge keep their edge distance
- small CRITICAL/RESTRICTED parts follow the larger part they share a net with (decoupling with its IC, TVS with its
  terminal, crystal caps with the crystal)
- everything else spreads
- unrouted boards only
- product limits (enclosure, hole pattern) are the owner's call: growth changes them

Problems the first real run found, now checked:
- Labels on the target side. Flipped parts landed next to existing labels, so 3 labels became ambiguous and a
  function row got an intruder; D was rejected. Now a flipped part keeps >= `label_gap` (0.6 mm) from the target
  side's silkscreen ink.
- Isolation bands. Scaling the band polygon widened the 2.5 mm band by s, so it ran into pads of parts that straddle
  it (Y capacitors). Now the band's centre line follows the growth and its width stays the same.
- New overlaps after growth. Attached parts can meet a neighbour. A settle step moves the smaller movable part to
  the nearest legal spot; whatever cannot be placed is reported as `unresolved`.
- Locked parts near an edge (connectors within 5 mm) keep their edge distance.
- Mounting holes are scaled with the board. This changes the hole pattern, so the enclosure must change: owner
  decision.

Reference result:
- D (side balance): 13 parts flipped, 16 new vias. Top cover 0.565 -> 0.556, measurable but small.
- E (D + x1.121, 80.5 x 115.7 -> 90.2 x 129.7 mm):
  - top cover 0.445
  - gaps < 0.10 mm: 92 -> 13; gaps < 0.25 mm: 166 -> 44
  - ambiguous labels 4 -> 0
  - DRC 0 errors
  - wire MST +15 %

- Proximity limits (decoupling to pin, TVS to terminal, crystal to MCU). Plain scaling stretched them: TVS 7 -> 11.4 mm.
  Config `proximity` ([{a: "C201.1", b: "U201.6", max: 4}]) fixes this:
  - `grow` moves every part joined by such rules as one block, like its most fixed member;
  - `rebalance` refuses a flip that takes a pad past its limit.
  - Keep the limits in one module that both the project gate and the layout config read.

Tests T45–T57 in `test_restructure.py`.

Tests T58–T63 in `test_profile.py`: profile lookup, no company or machine data in the core, links and anchors.
