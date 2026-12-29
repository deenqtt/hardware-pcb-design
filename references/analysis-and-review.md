# Analysis, simulation and review follow-up

Read this before you simulate a circuit, state a surge or lifetime result, or answer a design review. Every item below comes
from a mistake found in a real review. A result from this file is a calculation. The physical check stays `PENDING` until
measured.

**Contents:** [1. Numbers](#1-numbers) | [2. Transient simulation](#2-transient-simulation) | [3. One failed part](#3-one-failed-part) | [4. Surge per port](#4-surge-per-port) | [5. Stored data and flash life](#5-stored-data-and-flash-life) | [6. Test the model](#6-test-the-model) | [7. Answer a review](#7-answer-a-review)

## 1. Numbers

- Give each input its source: datasheet revision with page or table, standard clause, or measurement. Label it `min`, `typ`, `max` or
  `assumption`.
- Take the limit that hurts the result. A typical value is not a limit. When only a typical value exists, say so and show how
  far the result moves if it is wrong.
- Mark a value read from a curve, and any extrapolation beyond the curve.
- Report the result, the allowed range and the margin together. Name the corner that gave the worst case.
- Do not state a value you could not source. Write `TBD` and the decision that waits for it.

## 2. Transient simulation

Use ngspice or a small time-step model for hold-up, inrush, hot-plug, brown-out and surge.

| Check | Why |
| --- | --- |
| Model the real load: constant power or current, current limit, soft start, UVLO with hysteresis | A resistor load hides restart loops and foldback |
| Keep parallel branches separate, each with its own diode, resistance and capacitor | One lumped branch hides the part that carries the current |
| Include the source: resistance, cable inductance, current limit and **output capacitance** | The source capacitor can deliver far more current than its set limit |
| Include board capacitance after voltage bias, temperature and tolerance | The value on the BOM is not the working value |
| Run both slow and fast falling input, and an input that returns during the fall | Each finds a different failure |
| Combine corners: voltage, load, temperature, capacitance and tolerance together | One-at-a-time sweeps miss the worst case |
| Halve the time step and tighten the tolerance, then compare | A result that moves is a solver result, not a circuit result |

State the models used, what they leave out, and the range in which the answer holds.

## 3. One failed part

For each protection, supervisor and safety part, ask what happens when it is **open** and when it is **short**. For parts in
parallel, check that the remaining ones carry the full stress. For parts in series, check that the remaining one holds the
full voltage. Record the state of the output, whether the fault is detected, and any fire or shock risk.

## 4. Surge per port

Make one row for every external port, including antenna, USB, shield and service connectors.

| Column | Content |
| --- | --- |
| Requirement | Standard with edition, level, waveform, number of pulses, performance criterion |
| Source | Generator impedance and coupling network for this port type |
| Path in | Pins and mode: line to line, line to ground |
| Path out | Every way the current returns: PE, chassis screw, USB shield, coax shell, a second cable |
| Ground state | Repeat for each installation: floating, grounded, grounded through a peripheral |
| Stress | Current, clamp voltage at **that** current, energy or pulse power against the datasheet curve at temperature |
| Limit | Lowest absolute maximum behind the clamp, including the reverse-polarity FET and capacitors |
| Result | Margin, one-failed-part result, and `PENDING` lab test |

The generator for IEC 61000-4-5 has a 2 Ω effective output impedance. Added coupling resistors usually give 12 Ω for power
lines to ground and 42 Ω for unsymmetrical signal lines. Confirm the values, edition and coupling network with the test
laboratory, because they depend on the port type.

A linear estimate of the clamp voltage between the datasheet points is
`Vc(I) = Vbr_max + (Vc_max - Vbr_max) × I / Ipp`. Solve it together with `I = (Vsurge - Vc) / Z`. Do not scale a 10/1000 µs rating
to an 8/20 µs pulse without the pulse power curve of the datasheet.

A floating product does not remove the surge. The current finds the next connection to ground. A shield or connector
body that touches the enclosure can be that connection, so check its insulation.

## 5. Stored data and flash life

- Count **every** write: records, headers, acknowledgements, checkpoints, wear levelling and erase. Give a life per flash area. The
  busiest area sets the product life.
- `life = sectors × endurance / erases per day`, using the minimum endurance at the working temperature. State the event rate it assumes.
- Cut the power at every write and erase step in a model, then restart. Check that no acknowledged record is lost, none is
  sent as new twice without a way to detect it, and an old one never replaces a newer one.
- Delete a record only after the receiver confirms it. Define what happens when the storage is full, and report the loss.
- Include the hold-up time: the longest write or erase must finish before the supply drops below the flash minimum.

## 6. Test the model

A model that always passes proves nothing.

- Break each rule on purpose, one at a time, and confirm that the model reports it. List detected and undetected rules.
- When a broken rule is not detected, add a named scenario that needs the rule. Random runs alone rarely find it.
- Compare one case with a hand calculation, and one with a datasheet example when available.
- Keep the script with the design. Record the command, the number of cases and the result.

## 7. Answer a review

1. List every comment as a separate item with its link. Include questions and conditions inside a sentence.
2. Read the current file before you accept or reject an item. Reply with evidence in both cases.
3. When a number was wrong, withdraw it in every document that repeats it. Search the old value and the old wording.
4. Do not hide a changed conclusion in an edit. Say what was wrong, why, and what replaces it.
5. Separate three groups: fixed with evidence, waiting for a decision (name the role and the options), and waiting for a
   physical test.
6. Run the checks again on the final files. Quote counts from that run.
7. Reply per item in the reviewer's order, with links to the changed files. Do not resolve the reviewer's threads for them.
