#!/usr/bin/env python3
"""Compare an independently reviewed pin-map CSV with a KiCad XML netlist."""

import argparse
import csv
import sys
from collections import defaultdict
from xml.etree import ElementTree as ET


def audit(netlist_path, pin_map_path):
    root = ET.parse(netlist_path).getroot()
    if root.tag != "export" or root.find("nets") is None:
        raise ValueError("expected an XML netlist from kicad-cli sch export netlist --format kicadxml")
    pins = defaultdict(set)
    for net in root.findall("./nets/net"):
        for node in net.findall("node"):
            pins[node.attrib["ref"], node.attrib["pin"]].add(net.attrib["name"])
    mpns = {
        component.attrib["ref"]: component.findtext("./fields/field[@name='MPN']", "").strip()
        for component in root.findall("./components/comp")
    }

    findings = []
    checks = 0
    required = ("ref", "symbol_pin", "expected_net")
    with open(pin_map_path, encoding="utf-8-sig", newline="") as pin_map:
        rows = csv.DictReader(pin_map)
        if not set(required).issubset(rows.fieldnames or ()):
            raise ValueError("pin map requires ref, symbol_pin and expected_net columns")
        for row in rows:
            ref, pin, expected = ((row.get(field) or "").strip() for field in required)
            if not all((ref, pin, expected)) or None in row:
                raise ValueError(f"invalid or incomplete pin map row at line {rows.line_num}")
            checks += 1
            actual = pins.get((ref, pin))
            if not actual:
                findings.append(f"{ref}.{pin}: pin missing from the exported nets, expected {expected!r}")
            elif actual != {expected}:
                names = ", ".join(repr(name) for name in sorted(actual))
                findings.append(f"{ref}.{pin}: expected {expected!r}, found {names}")
            mpn = (row.get("mpn") or "").strip()
            if mpn and mpns.get(ref) != mpn:
                findings.append(f"{ref}: expected MPN {mpn!r}, found {mpns.get(ref) or '(missing MPN)'!r}")
    if not checks:
        raise ValueError("no pin checks in the reviewed CSV")
    return checks, list(dict.fromkeys(findings))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlist", help="KiCad XML netlist")
    parser.add_argument("pin_map", help="reviewed CSV with ref, symbol_pin, expected_net, and optional mpn")
    args = parser.parse_args(argv)
    try:
        checks, findings = audit(args.netlist, args.pin_map)
    except (OSError, UnicodeError, ValueError, ET.ParseError, KeyError, csv.Error) as error:
        print(f"Pin map input error: {error}", file=sys.stderr)
        return 2
    if findings:
        for finding in findings:
            print(finding, file=sys.stderr)
        return 1
    print(f"{checks} pin checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
