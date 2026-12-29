# Project profiles

The skill itself knows no company, no preferred part and no preferred fab. Those choices belong to a project and live in
a profile.

| File | Holds |
| --- | --- |
| `pcb-profile.md` in the project | Choices for one project. Copy of [the template](_template/PROFILE.md). |
| `profiles/<name>/PROFILE.md` in the skill | Choices shared by many projects of one team. Git ignores these folders, so they stay private unless you add them on purpose. |

## Which profile applies

```bash
python3 scripts/project_profile.py find  <project folder>
python3 scripts/project_profile.py init  <project folder>   # writes a blank pcb-profile.md, never overwrites
python3 scripts/project_profile.py check <project folder>   # lists the fields that are still TBD
```

1. `pcb-profile.md` in the project folder or a parent, up to the git root. With `extends: <name>` it builds on a named profile,
   and its own values win.
2. A named profile whose `match` patterns fit a folder name, a `.kicad_pro` name or the `owner/repo` of the git remote.
3. Neither. Ask the owner, then create one.

Never apply a named profile that did not match. Its parts, voltages and dimensions are wrong for other boards.

## What wins when sources disagree

Applicable law and safety standard, then the project's approved requirements and repository rules (`AGENTS.md`, mechanical
contract), then the project profile, then the named profile, then the skill's general guidance. Report a conflict to the
owner. A profile never lowers a safety requirement or replaces a datasheet.

## Questions for a new project

Ask only what the requirements do not already answer, and only what changes the design. Leave unknown answers as `TBD` and
name the decision that waits for them. A small hobby board needs only the first five.

1. What does the board do, and what does it connect to?
2. What powers it? Give minimum, nominal and maximum voltage, and the current.
3. Is any part above 50 V AC or 60 V DC, connected to mains, a large battery or a motor, or safety related?
4. Who makes and assembles it, how many, and at what target cost?
5. What size limits apply, and is there an enclosure?
6. Where is it used (temperature, moisture, outdoor cables), and where is it sold (which EMC and safety standards)?
7. Are there parts, suppliers, or a repository layout that must be used or avoided?

## Add a named profile

Create `profiles/<name>/PROFILE.md` with `name`, `match` and links to its own files. Keep `match` narrow. Put in it only what is
safe to publish if the skill repository is public. Never store credentials, customer data or prices under agreement.
