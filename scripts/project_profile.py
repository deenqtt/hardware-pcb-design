#!/usr/bin/env python3
"""Find, create and check the project profile that holds company and project choices.

  project_profile.py find  [DIR]   which profile applies to DIR
  project_profile.py init  [DIR]   write a blank pcb-profile.md in DIR (never overwrites)
  project_profile.py check [DIR]   list the fields that are still TBD

Lookup order: pcb-profile.md in DIR or a parent (up to the git root), then a named profile in
<skill>/profiles whose `match` patterns fit, then none. Standard library only.
"""
from __future__ import annotations

import argparse
import configparser
import fnmatch
import re
import sys
from pathlib import Path

NAME = "pcb-profile.md"
PROFILES = Path(__file__).resolve().parent.parent / "profiles"


def front_matter(path: Path) -> dict[str, object]:
    """Read `key: value` and `key: [a, b]` lines between the first two `---` lines."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, object] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        key, sep, value = line.partition(":")
        if not sep or not key.strip():
            continue
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            out[key.strip()] = [v.strip().strip("'\"") for v in value[1:-1].split(",") if v.strip()]
        else:
            out[key.strip()] = value.strip("'\"")
    raise ValueError(f"{path}: front matter has no closing ---")


def search_dirs(start: Path) -> list[Path]:
    """start and its parents up to the git root; only start when it is not inside a repository."""
    chain = [start, *start.parents]
    for i, d in enumerate(chain):
        if (d / ".git").exists():
            return chain[: i + 1]
    return [start]


def remote_slug(root: Path) -> str | None:
    """owner/repo of origin. The URL itself is never returned: it can hold credentials."""
    git = root / ".git"
    try:
        if git.is_file():  # worktree or submodule
            target = Path(git.read_text(encoding="utf-8").split(":", 1)[1].strip())
            git = target if target.is_absolute() else (root / target).resolve()
            common = git / "commondir"
            if common.exists():
                git = (git / common.read_text(encoding="utf-8").strip()).resolve()
        cfg = configparser.ConfigParser(strict=False, interpolation=None, allow_no_value=True)
        cfg.read_string(re.sub(r"(?m)^[ \t]+", "", (git / "config").read_text(encoding="utf-8")))
        url = cfg.get('remote "origin"', "url")
    except (OSError, IndexError, configparser.Error):
        return None
    m = re.search(r"([^/:]+/[^/]+?)(?:\.git)?/?$", url or "")
    return m.group(1) if m else None


def identities(dirs: list[Path]) -> list[str]:
    names = [d.name for d in dirs]
    names += [p.stem for p in sorted(dirs[0].glob("*.kicad_pro"))]
    slug = remote_slug(dirs[-1])
    return names + ([slug] if slug else [])


def find(start: Path, profiles: Path = PROFILES) -> tuple[Path | None, str]:
    dirs = search_dirs(start)
    for d in dirs:
        if (d / NAME).is_file():
            return d / NAME, "project file"
    hits = []
    for p in sorted(profiles.glob("*/PROFILE.md")):
        if p.parent.name.startswith("_"):
            continue
        for pattern in front_matter(p).get("match") or []:
            hit = next((n for n in identities(dirs) if fnmatch.fnmatchcase(n.lower(), pattern.lower())), None)
            if hit:
                hits.append((p, f"'{hit}' fits '{pattern}'"))
                break
    if len(hits) > 1:
        raise ValueError("more than one named profile fits: " + ", ".join(p.parent.name for p, _ in hits)
                         + f". Add a {NAME} with `extends:` to choose one.")
    return hits[0] if hits else (None, "no profile fits")


def base_of(path: Path, profiles: Path = PROFILES) -> Path | None:
    """The named profile a project file builds on."""
    name = front_matter(path).get("extends")
    if not name or name == "none":
        return None
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", str(name)):
        raise ValueError(f"{path}: bad profile name in extends: {name}")
    base = profiles / str(name) / "PROFILE.md"
    if not base.is_file():
        raise ValueError(f"{path}: extends '{name}', but {base} does not exist")
    return base


def open_fields(path: Path) -> list[str]:
    return [l.strip() for l in path.read_text(encoding="utf-8").splitlines() if re.search(r"\bTBD\b", l)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["find", "init", "check"])
    ap.add_argument("dir", nargs="?", default=".", type=Path)
    args = ap.parse_args(argv)
    start = args.dir.resolve()
    if not start.is_dir():
        print(f"ERROR: {start} is not a folder", file=sys.stderr)
        return 2
    try:
        if args.command == "init":
            target = start / NAME
            with target.open("x", encoding="utf-8") as f:
                f.write((PROFILES / "_template" / "PROFILE.md").read_text(encoding="utf-8"))
            print(f"created {target}")
            return 0
        path, why = find(start)
        if path is None:
            print(f"none: {why}. Ask the owner the questions in {PROFILES / 'README.md'}, then run init.")
            return 3
        print(f"profile: {path} ({why})")
        base = base_of(path)
        if base:
            print(f"extends: {base}")
        if args.command == "check":
            fields = open_fields(path)
            print("\n".join(["open fields:", *(f"  {x}" for x in fields)]) if fields else "open fields: none")
            return 1 if fields else 0
        return 0
    except FileExistsError:
        print(f"ERROR: {start / NAME} exists; edit it instead", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
