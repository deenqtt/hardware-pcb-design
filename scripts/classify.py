#!/usr/bin/env python3
"""Function and mobility of every part, from board data only. Works on any KiCad board.

  classify.py BOARD [--netlist X.net] [--config C.json] [--json OUT]

Evidence, strongest first: lock flag and mechanical geometry, net class of the pads, pin names (netlist file, or KiCad
net names such as "Net-(U1-FB)"), what the part is wired to, value and footprint library. The reference prefix is only
a hint. A part whose function is not found is RESTRICTED and marked uncertain, never FLEXIBLE.

Mobility, used by placement_refine.py:
  LOCKED              never moves (lock flag, holes, fiducials, edge connectors, config)
  CRITICAL            never moves in a revision (crystal and its capacitors, decoupling, feedback, timing, switch node,
                      termination, large ICs); a change needs a new placement decision by a person
  RESTRICTED          small moves, same side, same angle (protection, bulk, power path, ICs, unknown)
  PREFERRED_POSITION  small moves (test points, indicators and switches that are not locked)
  FLEXIBLE            local moves within the slack rules (pull resistors, LED resistors, slow RC parts)

Config: {"classes": {"REF": {"mobility": "LOCKED", "role": "...", "reason": "..."}}} overrides one part; the reason is
required and is printed in every report."""
import json, re, sys
from collections import Counter, defaultdict
import pcbnew
from silk_refdes import box, mm, prefix, screw

MOBILITY = ("LOCKED", "CRITICAL", "RESTRICTED", "PREFERRED_POSITION", "FLEXIBLE")
RULES = dict(
    edge_band=3.0,             # a connector whose courtyard is this close to the outline is a mechanical part
    plane=14,                  # a net with more pads is a supply or ground plane
    large_ic=16,               # an IC with this many pads or more is an anchor, not a revision candidate
    bulk=4.7e-6,               # capacitance from which a capacitor is bulk, not decoupling
    critical_class=r"DIFF|ETH|USB|RMII|MII|CLK|HS|RF|50R|90R|100R|LVDS|DDR",
    power_class=r"POWER|PWR|\d+V|HV|HIGH.?CURRENT",
    barrier_class=r"ISO|SURGE|CHASSIS|PE|EARTH",
)
GROUND = {"GND", "VSS", "AGND", "DGND", "PGND", "SGND", "GNDA", "GNDD", "RTN", "0V", "CHASSIS", "EARTH", "PE", "FGND", "COM", "RETURN"}
SUPPLY = re.compile(r"^[+-]?\d+V\d*|^V(CC|DD|IN|BUS|BAT|OUT|SYS|REF|DDA|DDIO|CAP|\+|-)|^(AVDD|DVDD|AVCC|VDDA|VREF|V\+|V-)", re.I)
PIN = dict(feedback=r"^(V?FB|ADJ|VSENSE|SENSE|FBK)$", switch=r"^(SW|LX|PH|SW\d)$", boot=r"^(BOOT|BST|CB|CBOOT)$",
           enable=r"^(EN|UVLO|RUN|SHDN|ON|EN/UVLO)$", timing=r"^(RT|RSET|RT/SYNC|FREQ|ILIM|ISET|RT\{SLASH\}SYNC|SS|TR|SS/TR|COMP)$",
           clock=r"^(XTAL|XIN|XOUT|XI|XO|OSC\w*|CLK\w*|X1|X2|OSC_IN|OSC_OUT)$", analog=r"^(VREF\w*|VCAP\w*|AREF|AVDD|VDDA|ADC\w*|AIN\w*|BIAS)$")
PROTECT = re.compile(r"SMAJ|SMBJ|SMCJ|SMF\d|TVS|ESD|PESD|SP0\d|TPD\d|SM712|PRTR|USBLC|CDSOD|P6KE|1\.5KE|SMDJ|PTVS|SRV\d|RCLAMP|ESDA|SMLVT|NUP\d", re.I)
SWNET = re.compile(r"^Net-\(.+-(SW|LX|PH)\d?\)$")     # KiCad names a net after the one pin it has; a user name like DIP1_SW is no switch node


def leaf(n):
    return n.split("/")[-1]


def is_ground(n):
    k = leaf(n).upper()
    return k.endswith("GND") or any(t in GROUND for t in re.split(r"[_\-\s(){}.]+", k) if t)


def is_supply(n):
    return bool(SUPPLY.search(leaf(n).lstrip("/")))


def farad(v):
    m = re.match(r"\s*([\d.]+)\s*([pnuµm]?)F?", v or "", re.I)
    if not m:
        return None
    try:
        return float(m[1]) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "": 1}[m[2].lower().replace("µ", "u") if m[2] else ""]
    except ValueError:
        return None


def ohm(v):
    m = re.match(r"\s*([\d.]+)\s*([RkKmM]?)(\d*)", v or "")
    if not m:
        return None
    try:
        x = float(m[1] + ("." + m[3] if m[3] else ""))
    except ValueError:
        return None
    return x * {"": 1, "R": 1, "k": 1e3, "K": 1e3, "m": 1e-3, "M": 1e6}[m[2]]


def read_netlist(path):
    """{(ref, pad): pin name} from a KiCad .net file; empty when no file is given."""
    if not path:
        return {}
    txt = open(path, encoding="utf8").read()
    out = {}
    for n in re.finditer(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)(?: \(pinfunction "([^"]*)"\))?', txt):
        if n[3]:
            out[n[1], n[2]] = n[3]
    return out


def pin_names(b, netfile=None):
    """Pin name per (ref, pad): netlist file first, then KiCad's own net name 'Net-(REF-PIN)'."""
    names = read_netlist(netfile)
    for f in b.GetFootprints():
        r = f.GetReference()
        for p in f.Pads():
            m = re.match(r"Net-\((.+)-(.+?)(-Pad\w+)?\)$", p.GetNetname())
            if (r, p.GetNumber()) not in names and m and m[1] == r:
                names[r, p.GetNumber()] = m[2]
    return {k: v.upper().replace("{SLASH}", "/") for k, v in names.items()}


def nets_of(b):
    N = defaultdict(list)
    for f in b.GetFootprints():
        for p in f.Pads():
            n = p.GetNetname()
            if n and not n.startswith("unconnected"):
                N[n].append((f.GetReference(), p.GetNumber()))
    return N


def classify(b, netfile=None, cfg=None):
    """{ref: dict(role, mobility, reason, certain)}"""
    cfg = cfg or {}
    R = {**RULES, **cfg.get("rules", {})}
    names, N = pin_names(b, netfile), nets_of(b)
    F = {f.GetReference(): f for f in b.GetFootprints()}
    e = box(b.GetBoardEdgesBoundingBox())
    plane = {n for n, v in N.items() if len(v) > R["plane"] or is_ground(n) or is_supply(n)}
    ground = {n for n in N if is_ground(n)}
    lib = lambda f: f.GetFPIDAsString().split(":")[0].upper()
    kinds = {}
    for r, f in F.items():
        k, L = prefix(r), lib(f)
        kinds[r] = ("led" if "LED" in L or "LED" in f.GetFPIDAsString().upper() or (k == "D" and "LED" in f.GetValue().upper()) else
                    "crystal" if k in ("Y", "X") or L.startswith(("CRYSTAL", "OSCILLATOR")) else
                    "ic" if k in ("U", "IC") else k)
    out = {}

    def put(r, role, mob, why, certain=True):
        out[r] = dict(role=role, mobility=mob, reason=why, certain=certain)

    for r, f in sorted(F.items()):
        k, L, pads = prefix(r), lib(f), list(f.Pads())
        my = {p.GetNumber(): p.GetNetname() for p in pads}
        cls = {p.GetNetClassName() for p in pads if p.GetNetname() and p.GetNetname() not in plane}     # plane classes say nothing about the part
        pinname = {q: names.get((r, q), "") for q in my}
        # names of the pins this part is wired to on other parts
        far = defaultdict(set)
        for q, n in my.items():
            if n and n not in plane:
                for o, op in N.get(n, ()):
                    if o != r:
                        far[q].add((o, names.get((o, op), "")))
        farnames = {nm_ for v in far.values() for _, nm_ in v}
        farkinds = {kinds.get(o) for v in far.values() for o, _ in v}
        matches = lambda key, pool: any(re.match(PIN[key], x) for x in pool if x)
        cy = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
        q = box(cy.BBox()) if cy.OutlineCount() else box(f.GetBoundingBox(False))
        at_edge = min(q[0] - e[0], q[1] - e[1], e[2] - q[2], e[3] - q[3]) < R["edge_band"]
        crit_cls = any(re.search(R["critical_class"], c, re.I) for c in cls)
        pow_cls = any(re.search(R["power_class"], c, re.I) for c in cls)
        if f.IsLocked():
            put(r, "locked part", "LOCKED", "lock flag in the board")
        elif screw(f) or "MOUNTINGHOLE" in L:
            put(r, "mounting hole", "LOCKED", "mounting hole (geometry)")
        elif "FIDUCIAL" in L or k == "FID":
            put(r, "fiducial", "LOCKED", "fiducial")
        elif k in ("J", "P", "CN", "X") and kinds[r] != "crystal" or L.startswith(("CONNECTOR", "TERMINALBLOCK")):
            put(r, "connector", "LOCKED" if at_edge else "PREFERRED_POSITION", "external connector at the outline" if at_edge else "internal connector")
        elif k in ("SW", "S") or L.startswith("BUTTON_SWITCH"):
            put(r, "switch", "LOCKED" if at_edge else "PREFERRED_POSITION", "switch at the outline" if at_edge else "switch")
        elif kinds[r] == "led":
            put(r, "indicator", "PREFERRED_POSITION", "indicator LED, position seen by the user")
        elif k == "TP" or L.startswith("TESTPOINT"):
            put(r, "test point", "PREFERRED_POSITION", "test point, probe access")
        elif kinds[r] == "crystal":
            put(r, "crystal/oscillator", "CRITICAL", "clock source")
        elif kinds[r] == "ic":
            sw = matches("switch", pinname.values()) or any(kinds.get(o) == "L" for q_, v in far.items() for o, _ in v if re.match(PIN["switch"], pinname.get(q_, "")))
            if sw:
                put(r, "switching regulator", "CRITICAL", "IC with a switch-node pin")
            elif len(pads) >= R["large_ic"]:
                put(r, "large IC", "CRITICAL", f"IC with {len(pads)} pads, anchor of its circuit")
            elif any(PROTECT.search(x) for x in (f.GetValue(), f.GetFPIDAsString())):
                put(r, "protection IC", "RESTRICTED", "ESD/TVS array")
            else:
                put(r, "IC", "RESTRICTED", "IC")
        elif k in ("L", "FB", "FL"):
            sw = farnames & {"SW", "LX", "PH"} or any(SWNET.match(n) for n in my.values())
            put(r, "switch-node inductor" if sw and k == "L" else "inductor/filter", "CRITICAL" if sw and k == "L" else "RESTRICTED",
                "inductor on a switch node" if sw and k == "L" else "power path filter")
        elif k in ("F", "RV", "GDT", "VAR") or L.startswith("FUSE"):
            put(r, "protection", "RESTRICTED", "fuse/varistor/GDT, surge path")
        elif k == "C":
            v, nets = farad(f.GetValue()), [n for n in my.values() if n]
            grounds = [n for n in nets if n in ground]
            if len(set(grounds)) >= 2:
                put(r, "Y/bridge capacitor", "RESTRICTED", "capacitor between two grounds, part of a barrier")
            elif "crystal" in farkinds:
                put(r, "crystal load capacitor", "CRITICAL", "on a crystal pin")
            elif matches("boot", farnames | set(pinname.values())):
                put(r, "bootstrap capacitor", "CRITICAL", "on a BOOT pin")
            elif matches("feedback", farnames) or matches("timing", farnames):
                put(r, "feedback/compensation capacitor", "CRITICAL", "on a FB/COMP/SS pin")
            elif grounds and any(n in plane for n in nets if n not in ground):
                big = v is not None and v >= R["bulk"] or "CP_" in f.GetFPIDAsString().upper()
                ic = any(kinds.get(o) == "ic" for n in nets if n not in ground for o, _ in N[n])
                if big:
                    put(r, "bulk capacitor", "RESTRICTED", f"{f.GetValue()} on a supply")
                elif ic:
                    put(r, "decoupling capacitor", "CRITICAL", "supply to ground beside an IC", v is not None)
                else:
                    put(r, "supply capacitor", "RESTRICTED", "supply to ground, no IC on the net")
            elif matches("analog", farnames):
                put(r, "analog capacitor", "CRITICAL", "on a reference or ADC pin")
            elif crit_cls:
                put(r, "signal capacitor", "CRITICAL", "on a controlled-impedance net class")
            elif nets:
                put(r, "filter capacitor", "FLEXIBLE", "signal capacitor on a slow net", False)
            else:
                put(r, "capacitor", "RESTRICTED", "no net", False)
        elif k == "R":
            v = ohm(f.GetValue())
            nets = [n for n in my.values() if n]
            if matches("feedback", farnames):
                put(r, "feedback resistor", "CRITICAL", "on a FB pin")
            elif matches("timing", farnames):
                put(r, "timing/setting resistor", "CRITICAL", "on a RT/ILIM/ISET pin")
            elif crit_cls:
                put(r, "termination/series resistor", "CRITICAL", "on a controlled-impedance net class")
            elif v is not None and v <= 1.0:
                put(r, "current sense / shunt", "RESTRICTED", f"{f.GetValue()} in a current path")
            elif matches("enable", farnames):
                put(r, "enable divider", "RESTRICTED", "on an EN/UVLO pin, high impedance")
            elif matches("analog", farnames):
                put(r, "analog resistor", "CRITICAL", "on a reference or ADC pin")
            elif "led" in farkinds:
                put(r, "LED resistor", "FLEXIBLE", "series resistor of an indicator")
            elif pow_cls:
                put(r, "power path resistor", "RESTRICTED", "on a power net class")
            elif any(n in plane for n in nets):
                put(r, "pull resistor", "FLEXIBLE", "one end on a supply or ground")
            elif nets:
                put(r, "signal resistor", "FLEXIBLE", "series or divider resistor on a slow net", False)
            else:
                put(r, "resistor", "RESTRICTED", "no net", False)
        elif k == "D":
            sw = farnames & {"SW", "LX", "PH"} or any(SWNET.match(n) for n in my.values())
            nets = [n for n in my.values() if n]
            if sw:
                put(r, "switch-node diode", "CRITICAL", "on a switch node")
            elif PROTECT.search(f.GetValue() + " " + f.GetFPIDAsString()):
                put(r, "TVS/ESD", "RESTRICTED", "protection, keep at the entry")
            elif any(n in ground for n in nets) and any(n in plane and n not in ground for n in nets):
                put(r, "supply clamp", "RESTRICTED", "diode from a supply to ground")
            elif pow_cls:
                put(r, "power diode", "RESTRICTED", "on a power net class")
            else:
                put(r, "diode", "FLEXIBLE", "signal or clamp diode on a slow net", False)
        elif k == "Q":
            put(r, "power transistor" if pow_cls else "transistor", "RESTRICTED" if pow_cls else "FLEXIBLE", "on a power net class" if pow_cls else "small signal switch", pow_cls)
        else:
            put(r, "unknown", "RESTRICTED", f"no rule for prefix {k}, kept conservative", False)
        if crit_cls and out[r]["mobility"] in ("FLEXIBLE", "RESTRICTED", "PREFERRED_POSITION") and out[r]["role"] not in ("indicator", "test point"):
            out[r].update(mobility="CRITICAL", reason=out[r]["reason"] + "; pad on a controlled-impedance net class")
    for r, o in cfg.get("classes", {}).items():
        if r in out:
            if not o.get("reason"):
                raise ValueError(f"config class for {r} has no reason")
            out[r] = dict(out[r], **o, certain=True, override=True)
    return out


def summary(c):
    return dict(Counter(v["mobility"] for v in c.values())), sorted(r for r, v in c.items() if not v["certain"])


if __name__ == "__main__":
    A = sys.argv
    arg = lambda k: A[A.index(k) + 1] if k in A else None
    cfg = json.load(open(arg("--config"))) if arg("--config") else {}
    c = classify(pcbnew.LoadBoard(A[1]), arg("--netlist"), cfg)
    n, u = summary(c)
    print("mobility", n)
    print("roles", dict(Counter(v["role"] for v in c.values())))
    print("uncertain", len(u), u[:40])
    if arg("--json"):
        json.dump(c, open(arg("--json"), "w"), indent=1)
