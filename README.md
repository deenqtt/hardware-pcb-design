# hardware-pcb-design

An agent skill for designing and checking PCBs in KiCad 10. It runs from Claude Code, Codex, Antigravity (`agy`) or
any agent that reads `SKILL.md` skills.

It covers the whole board flow: requirements, schematic, placement, routing, enclosure, manufacturing files and
lab bring-up, for any kind of board. It has no built-in company, part list, fab or machine. It ships three kinds of content:

- **Rules in `references/`.** The agent loads only the file for the current phase.
- **Python tools in `scripts/`.** These measure a `.kicad_pcb` file, check changes and generate layout candidates.
- **Profiles in `profiles/`.** Choices of one project or team: voltages, standards, fab, approved parts, repository layout.

`SKILL.md` is the entry point for agents. It holds the 7-phase pipeline, the quality gates and a routing table to
the references.

Start a new design by describing the product, its requirements and how it will be built and tested. The agent records the source and limits for each critical part choice, checks the pin map and worst-case margins, and gathers evidence for placement, assembly and release. See [the design evidence checklist](references/design-evidence.md).

## Make it yours

The agent looks for `pcb-profile.md` in your project. If there is none, it asks a few questions and offers to create one.
You can also start it yourself:

```bash
python3 scripts/project_profile.py init  my-board/   # blank pcb-profile.md, never overwrites
python3 scripts/project_profile.py check my-board/   # what is still TBD
python3 scripts/detect_tools.py                      # KiCad, Python and FreeRouting on this machine
```

A team can keep shared choices in `profiles/<name>/`. That profile loads only for projects that match its patterns, and
Git ignores it by default. See [profiles/README.md](profiles/README.md).

## What the tools do

| Tool | Purpose |
| --- | --- |
| `pcb_calc.py` | Physics calculator: trace width, vias, crystal load caps, I2C pull-ups, clearance, power, impedance, critical length. Run `--help`. |
| `project_profile.py` | Find, create and check the project profile. |
| `detect_tools.py` | Report installed KiCad, Python packages, FreeRouting and simulators. |
| `pin_map.py` | Check reviewed pin/net assertions and MPNs against a KiCad XML netlist. |
| `layout.py` | Pipeline that produces review versions A/B/C/D/E of a board and measures each one. Modes: `review`, `label`, `placement`, `full`, `rebalance`, `grow`. |
| `classify.py` | Gives every part a role and a mobility class: LOCKED, CRITICAL, RESTRICTED, PREFERRED_POSITION or FLEXIBLE. |
| `density.py` | Courtyard cover and pinch maps for each side. |
| `silk_refdes.py` | Places and checks reference designators and sourced function labels. Accepts explicit assembly drawing locations for optional reference omissions. |
| `placement_refine.py` | Small, logged moves that fix measured problems. Its hard rules: no new overlap, no pad in an isolation band, wire slack respected. |
| `rebalance.py` | Moves small parts from the crowded side to the free side. Checks part height, keepouts, labels, proximity rules and vias. |
| `grow.py` | Enlarges the board outline and spreads the placement. Edge connectors stay on their edge, proximity groups move as blocks, isolation bands keep their width. Unrouted boards only. |
| `board_diff.py` | Shows what changed between two boards and enforces what each mode may change. |
| `placement_audit.py` | Audits a placement: 3D models, polarity marks, part identity across versions. |

Each mode is explained in `references/layout-automation.md`.

## Requirements

- Git and at least one signed-in CLI. Install the CLI first if you do not have it yet. [Codex](https://learn.chatgpt.com/docs/codex/cli) · [Claude Code](https://code.claude.com/docs/en/setup) · [Antigravity CLI](https://antigravity.google/docs/getting-started/)
- KiCad 10.0.x with its Python module `pcbnew` (tested with 10.0.9), and `kicad-cli` on `PATH`.
- Python 3.12 with `numpy`, `shapely` and `scipy` (tested with numpy 2.4, shapely 2.1, scipy 1.17).
- Optional:
  - FreeRouting 2.6 for autorouting;
  - `build123d` for the enclosure and sticker tools described in `references/cad-enclosure-and-sticker.md`.

The skill instructions load independently of KiCad. The layout scripts need a Python interpreter that imports
`pcbnew`, NumPy, Shapely and SciPy in the same environment. `pcb_calc.py` and `pin_map.py` use the Python standard
library. A FreeRouting installation is optional for a separate routing task. This repo does not ship a trace router.

On Ubuntu, use the Python environment that can see the KiCad installation. Check it from the same shell where you
will start the agent.

```bash
kicad-cli version
python3 -c 'import pcbnew, numpy, shapely, scipy; print(pcbnew.Version())'
```

On native Windows, start with the Python bundled with your KiCad 10.0 installation. Adjust `$kicadBin` if you
installed KiCad elsewhere. Use that interpreter for the layout scripts and their dependencies.

```powershell
$kicadBin = Join-Path $env:ProgramFiles 'KiCad\10.0\bin'
$kicadPython = Join-Path $kicadBin 'python.exe'
& (Join-Path $kicadBin 'kicad-cli.exe') version
& $kicadPython -c 'import pcbnew, numpy, shapely, scipy; print(pcbnew.Version())'
```

If the second command fails, resolve the Python environment before running layout automation and tell your agent
which interpreter passed the check. On Windows, use WSL with the Ubuntu setup if your KiCad Python environment
is easier to configure there. Run the CLI, install the skill and check KiCad from the same WSL environment.
[KiCad Python bindings](https://dev-docs.kicad.org/en/apis-and-binding/pcbnew/)

## Install

### Ubuntu and other Linux systems

Run the install line for each CLI you want to use. Codex and Antigravity can share a single checkout.

```bash
repo=https://github.com/deenqtt/hardware-pcb-design.git

# Codex CLI and Antigravity CLI (shared)
git clone "$repo" "$HOME/.agents/skills/hardware-pcb-design"

# Claude Code
git clone "$repo" "$HOME/.claude/skills/hardware-pcb-design"
```

For an Antigravity-only install, use this command in place of the shared install.

```bash
git clone https://github.com/deenqtt/hardware-pcb-design.git "$HOME/.gemini/config/skills/hardware-pcb-design"
```

For one checkout across all three tools, run `bash ~/.agents/skills/hardware-pcb-design/install.sh`
after the shared clone and use its Claude symlink in place of a second clone.

### Windows PowerShell

Open PowerShell with Git on `PATH`. These commands clone directly into the skill folders.

```powershell
$repo = 'https://github.com/deenqtt/hardware-pcb-design.git'

# Codex CLI and Antigravity CLI (shared)
git clone $repo (Join-Path $HOME '.agents\skills\hardware-pcb-design')

# Claude Code
git clone $repo (Join-Path $HOME '.claude\skills\hardware-pcb-design')
```

For an Antigravity-only install, use this command in place of the shared install.

```powershell
git clone https://github.com/deenqtt/hardware-pcb-design.git (Join-Path $HOME '.gemini\config\skills\hardware-pcb-design')
```

To update an existing install, run `git pull --ff-only` in each actual checkout. Reopen the CLI if the
updated skill does not appear. In an open Antigravity CLI session, `/skills reload` refreshes the list.
An Antigravity-specific copy takes precedence over a shared copy with the same name. Keep one active copy
per CLI when testing.
[Codex skill locations](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) ·
[Claude Code skill locations](https://code.claude.com/docs/en/skills#choose-where-skills-load) ·
[Antigravity CLI skill locations](https://antigravity.google/docs/skills/?tab=ide#antigravity-cli)

### Uninstall

Move the `hardware-pcb-design` folder outside the corresponding skills directory. If you used the Bash
installer, remove its `hardware-pcb-design` symlink from `~/.claude/skills` as well. For older installs,
check for same-name links in `~/.codex/skills` and `~/.gemini/antigravity/skills` and remove any you created.
Restart the CLI or reload its skills list after the change.

## Use

Start the CLI from your PCB project's folder and type the invocation **inside its prompt**.

| CLI | Start from the terminal | Type at the agent prompt |
| --- | --- | --- |
| Codex | `codex` | `$hardware-pcb-design` |
| Claude Code | `claude` | `/hardware-pcb-design` |
| Antigravity | `agy` | `/hardware-pcb-design` |

The name loads the skill. Add the task right after it so the agent knows which file and phase to work on.
For the first test, use an existing board and ask for a read-only review. For example, in Codex:

```text
$hardware-pcb-design Review pcb/rev-a/board.kicad_pcb. Run layout.py in review mode,
write the report to out/pcb-review, and report the top placement and silkscreen findings.
Keep board files untouched and leave routing out of this test.
```

Use the same task after `/hardware-pcb-design` in Claude Code or Antigravity. For a new schematic, ask the
agent to start from `requirements.md` and produce the power tree, component shortlist with datasheet citations,
and pin map before drawing. An ordinary prompt can also trigger the skill, but the explicit invocation makes
the first test easier to reproduce.
[Codex skills](https://learn.chatgpt.com/docs/build-skills) ·
[Claude Code skills](https://code.claude.com/docs/en/skills) ·
[Antigravity slash commands](https://antigravity.google/docs/slash-commands/)

The tools also run on their own:

```bash
cd scripts
python3 layout.py board.kicad_pcb --mode review --out review/
python3 layout.py board.kicad_pcb --mode label --out label-review/ --config layout.json
python3 layout.py board.kicad_pcb --mode full --out placement-review/ --config layout.json --netlist board.net --render
```

`review` and `label` accept routed boards. `placement`, `full`, `rebalance` and `grow` refuse boards containing tracks or vias.
Choose an `--out` directory separate from the inputs. Compare the candidates using `report.md` and the renders,
then apply the release checks before promoting one.

### Project config (`layout.json`)

All keys are optional. A project generates this file from its own data:

```json
{
  "functions": [],      "keepouts": [],
  "silkscreen": {"assembly_drawing": "out/assembly-top.pdf", "omit_refdes": {"R31": "grid C2"}},
  "classes":   {"C217": {"mobility": "RESTRICTED", "reason": "..."}},
  "rebalance": {"max_height": {"B": 3.0}, "target": 0.45},
  "grow":      {"scale": 1.12},
  "proximity": [{"a": "C201.1", "b": "U201.6", "max": 4, "rule": "100 nF MCU"}]
}
```

## Develop

Layout:

```
SKILL.md              entry point for agents (keep it short: it is loaded on every trigger)
references/*.md       phase rules, loaded on demand
profiles/             project and team choices, with a blank template
scripts/*.py          tools; scripts/test_*.py regression tests on synthetic boards
CHANGELOG.md          what changed and why
```

Run every test before each commit (about 1 minute):

```bash
python3 -m unittest discover -s scripts
```

Tests are numbered (T13–T63). The test map is in `references/layout-automation.md`.

Ground rules that kept this skill honest:

1. **Fixes are generic.** Fix the tool, not the board in front of you. No project or company names, required parts or
   local paths in `SKILL.md`, `references/` or `scripts/` (T62 checks this). They go in a profile or the project's config.
2. **Every bug found on a real board gets a regression test**, and the test must fail on the old code.
3. **Every move is logged with its reason.** A version that breaks a hard rule is rejected, not "mostly fine".
4. **Docs describe only what is implemented and measured.**
5. Route when the owner requests a routing task. Mark a lab test PASS after measuring its result.

## Status

The skill was developed and validated on three real KiCad 10 boards. The reference case was a 12 DI / 6 DO
Ethernet I/O board with 405 parts on 4 layers, with a 2.5 mm isolation band. `CHANGELOG.md` records what was found
on that board and how each finding was fixed.
