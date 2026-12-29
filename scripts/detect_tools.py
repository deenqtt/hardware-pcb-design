#!/usr/bin/env python3
"""Report which PCB tools this machine has, so that no path or version is assumed.

  detect_tools.py [--python PATH ...] [--json]

Looks on PATH, in common KiCad install folders, and in interpreters given with --python or the
KICAD_PYTHON variable. FreeRouting is located but never started: some versions open a window on
an unknown flag. Exit code 0 when kicad-cli and a pcbnew interpreter are found, else 1.
"""
from __future__ import annotations

import argparse
import ctypes.util
import glob
import json
import os
import shutil
import subprocess
import sys

MODULES = ["pcbnew", "numpy", "shapely", "scipy", "build123d", "cadquery", "trimesh", "ezdxf",
           "matplotlib", "PIL", "pymupdf", "sexpdata", "kiutils"]
PROBE = (
    "import importlib,json,sys\n"
    "from importlib import metadata as md\n"
    "out={}\n"
    f"for m in {MODULES!r}:\n"
    "    try:\n"
    "        mod=importlib.import_module(m)\n"
    "    except BaseException: continue\n"
    "    v=mod.Version() if m=='pcbnew' else None\n"
    "    if v is None:\n"
    "        try: v=md.version({'PIL':'pillow'}.get(m,m))\n"
    "        except md.PackageNotFoundError: v=getattr(mod,'__version__','?')\n"
    "    out[m]=str(v)\n"
    "print('@@'+json.dumps({'python':sys.version.split()[0],'modules':out}))\n"
)
KICAD_DIRS = [
    r"C:\Program Files\KiCad\*\bin",
    "/Applications/KiCad/KiCad.app/Contents/MacOS",
    "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin",
]


def run(cmd: list[str], timeout: int = 60) -> str | None:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (p.stdout + p.stderr).strip() if p.returncode == 0 else None


def locate(*names: str) -> str | None:
    dirs = [d for pattern in KICAD_DIRS for d in sorted(glob.glob(pattern), reverse=True)]
    for n in names:
        hit = shutil.which(n) or shutil.which(n, path=os.pathsep.join(dirs) or os.devnull)
        if hit:
            return hit
    return None


def pythons(extra: list[str]) -> list[str]:
    names = [*extra, os.environ.get("KICAD_PYTHON", ""), sys.executable, "/usr/bin/python3",
             shutil.which("python3") or "", locate("python.exe", "python3") or ""]
    # Wrappers on PATH such as `<project>-python`, which often point at a virtual environment.
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if d.startswith(os.path.expanduser("~")):
            names += sorted(glob.glob(os.path.join(d, "*-python")))
    out: list[str] = []
    for n in names:
        path = shutil.which(n) if n else None
        if path and path not in out:
            out.append(path)
    return out


def detect(extra: list[str]) -> dict:
    cli = locate("kicad-cli", "kicad-cli.exe")
    version = run([cli, "version"]) if cli else None
    tools = {n: locate(n) for n in ("freerouting", "java", "gerbv", "ngspice")}
    tools["libngspice"] = ctypes.util.find_library("ngspice")
    found = []
    for p in pythons(extra):
        text = run([p, "-c", PROBE], timeout=120)
        line = next((l for l in (text or "").splitlines() if l.startswith("@@")), None)
        if line:
            found.append({"path": p, **json.loads(line[2:])})
    return {"kicad_cli": {"path": cli, "version": version}, "tools": tools, "pythons": found}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--python", action="append", default=[], help="interpreter to test (repeatable)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    r = detect(args.python)
    ok = bool(r["kicad_cli"]["version"]) and any("pcbnew" in p["modules"] for p in r["pythons"])
    if args.json:
        print(json.dumps(r, indent=2))
        return 0 if ok else 1
    print(f"kicad-cli   : {r['kicad_cli']['version'] or 'NOT FOUND'}  {r['kicad_cli']['path'] or ''}")
    for n, p in r["tools"].items():
        print(f"{n:<12}: {p or 'not found'}")
    for p in r["pythons"]:
        print(f"python      : {p['path']} ({p['python']})")
        print("              " + (", ".join(f"{m} {v}" for m, v in p["modules"].items()) or "no PCB modules"))
    layout = [p["path"] for p in r["pythons"] if {"pcbnew", "numpy", "shapely", "scipy"} <= p["modules"].keys()]
    print(f"layout tools: {layout[0] if layout else 'no interpreter has pcbnew, numpy, shapely and scipy together'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
