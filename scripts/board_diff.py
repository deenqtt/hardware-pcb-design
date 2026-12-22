#!/usr/bin/env python3
"""What changed between two versions of one KiCad board, split by origin: placement, design data, routing, silkscreen.

  board_diff.py BEFORE AFTER [--mode label|placement|review] [--json OUT]     exit 1 when the mode forbids a change found

Parts are matched by a stable identity: schematic path when it is unique, else reference + footprint, else footprint +
value + net of every pad. A renumbered part is reported as renamed, not as a move. Parts without a path (fiducials,
holes) are matched by reference and footprint, so two fiducials can not swap identity.

Modes (what may change):
  review     nothing
  label      reference text position/angle/size/visibility, function texts in the silk group
  placement  the above plus part position and angle; side only when allow_side is set; never nets, footprints, outline
"""
import json, sys
from collections import Counter, defaultdict
import numpy as np
import pcbnew

mm = pcbnew.ToMM
SILK = (pcbnew.F_SilkS, pcbnew.B_SilkS)


def require_unrouted(board):
    if len(board.GetTracks()):
        raise ValueError("Board has tracks or vias. Physical placement modes require an unrouted board; use review or label mode.")


def xy(point):
    return point.x, point.y


def pad_geometry(footprint):
    """Pad properties in the footprint's local frame with front-side layer names."""
    if footprint.IsFlipped():
        footprint = pcbnew.FOOTPRINT(footprint)
        footprint.Flip(footprint.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    result = Counter()
    for pad in footprint.Pads():
        layers = tuple(pad.GetLayerSet().Seq())
        copper_layers = [layer for layer in layers if pcbnew.IsCopperLayer(layer)]
        shapes = []
        for layer in copper_layers or [pad.GetLayer()]:
            shape = pad.GetShape(layer)
            vertices = ()
            if shape == pcbnew.PAD_SHAPE_CUSTOM:
                polygon = pad.GetCustomShapeAsPolygon(layer)
                vertices = tuple(xy(polygon.CVertex(i)) for i in range(polygon.TotalVertices()))
            shapes.append((layer, shape, xy(pad.GetSize(layer)), xy(pad.GetOffset(layer)),
                           xy(pad.GetDelta(layer)), pad.GetRoundRectRadiusRatio(layer),
                           pad.GetChamferRectRatio(layer), pad.GetChamferPositions(layer), vertices))
        result[(pad.GetNumber(), xy(pad.GetFPRelativePosition()),
                round(pad.GetFPRelativeOrientation().AsDegrees() % 360, 6) % 360,
                pad.GetAttribute(), pad.GetDrillShape(), xy(pad.GetDrillSize()),
                layers, tuple(shapes))] += 1
    return result


def ident(b):
    """{key: footprint}. Keys are stable between versions of one design."""
    F = list(b.GetFootprints())
    paths = Counter(f.GetPath().AsString() for f in F)
    out = {}
    for f in F:
        p = f.GetPath().AsString()
        k = ("path", p) if p and paths[p] == 1 else ("ref", f.GetReference(), f.GetFPIDAsString())
        if k in out:
            k = ("pads", f.GetFPIDAsString(), f.GetValue(), tuple(sorted((q.GetNumber(), q.GetNetname()) for q in f.Pads())), id(f))
        out[k] = f
    return out


def pose(f):
    return mm(f.GetPosition().x), mm(f.GetPosition().y), f.GetOrientationDegrees() % 360, "B" if f.IsFlipped() else "F"


def text_state(t, f=None):
    o = f.GetPosition() if f else pcbnew.VECTOR2I(0, 0)
    return (t.IsVisible(), t.GetLayer(), round(mm(t.GetPosition().x - o.x), 3), round(mm(t.GetPosition().y - o.y), 3),
            round(t.GetTextAngleDegrees(), 2) % 360, round(mm(t.GetTextHeight()), 3), round(mm(t.GetTextWidth()), 3), round(mm(t.GetTextThickness()), 3), t.IsMirrored())


def copper(b):
    out = Counter()
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            out["via", t.GetPosition().x, t.GetPosition().y, t.GetWidth(pcbnew.F_Cu), t.GetDrillValue(), t.GetNetname()] += 1
        else:
            out[t.GetClass(), t.GetLayer(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetWidth(), t.GetNetname()] += 1
    return out


def zones(b):
    out = Counter()
    for z in b.Zones():
        o = z.Outline()
        pts = tuple((o.CVertex(i).x, o.CVertex(i).y) for i in range(o.TotalVertices()))
        out[z.GetIsRuleArea(), z.GetNetname(), tuple(z.GetLayerSet().Seq()), z.GetZoneName(), pts] += 1
    return out


def drawings(b, silk):
    out = Counter()
    for d in b.GetDrawings():
        if (d.GetLayer() in SILK) != silk:
            continue
        bb = d.GetBoundingBox()
        out[d.GetClass(), d.GetLayer(), bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom(), d.GetText() if hasattr(d, "GetText") else ""] += 1
    return out


def diff(a, b):
    A, B = ident(a), ident(b)
    r = defaultdict(list)
    for k in sorted(set(A) | set(B), key=str):
        if k not in B:
            r["removed"].append(A[k].GetReference()); continue
        if k not in A:
            r["added"].append(B[k].GetReference()); continue
        f, g = A[k], B[k]
        n = g.GetReference()
        if f.GetReference() != n:
            r["renamed"].append((f.GetReference(), n))
        p, q = pose(f), pose(g)
        d = float(np.hypot(p[0] - q[0], p[1] - q[1]))
        if d > .001 or abs((p[2] - q[2] + 180) % 360 - 180) > .01 or p[3] != q[3]:
            r["placement"].append(dict(ref=n, before=p, after=q, distance=round(d, 3), rotated=abs((p[2] - q[2] + 180) % 360 - 180) > .01, side=p[3] != q[3]))
        if f.GetFPIDAsString() != g.GetFPIDAsString():
            r["footprint"].append((n, f.GetFPIDAsString(), g.GetFPIDAsString()))
        if pad_geometry(f) != pad_geometry(g):
            r["pad_geometry"].append(n)
        if f.GetValue() != g.GetValue():
            r["value"].append((n, f.GetValue(), g.GetValue()))
        P = lambda x: {(q_.GetNumber(), i): q_.GetNetname() for i, q_ in enumerate(sorted(x.Pads(), key=lambda q_: (q_.GetNumber(), q_.GetPosition().x, q_.GetPosition().y)))}
        pa, pb = P(f), P(g)
        bad = sorted({k_[0] for k_ in set(pa) | set(pb) if pa.get(k_) != pb.get(k_)})
        if bad:
            r["nets"].append((n, bad))
        if text_state(f.Reference(), f) != text_state(g.Reference(), g):
            r["silk_reference"].append(n)
        if f.GetAttributes() != g.GetAttributes() or f.IsLocked() != g.IsLocked():
            r["attributes"].append(n)
    for name, fn in (("routing", copper), ("zones", zones)):
        x, y = fn(a), fn(b)
        if x != y:
            r[name] = dict(removed=sum((x - y).values()), added=sum((y - x).values()))
    e = lambda x: Counter((d.GetClass(), d.GetStart().x, d.GetStart().y, d.GetEnd().x, d.GetEnd().y) for d in x.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts)
    if e(a) != e(b):
        r["outline"] = True
    x, y = drawings(a, True), drawings(b, True)
    if x != y:
        r["silk_board"] = dict(removed=sum((x - y).values()), added=sum((y - x).values()))
    x, y = drawings(a, False), drawings(b, False)
    if x != y:
        r["other_drawings"] = dict(removed=sum((x - y).values()), added=sum((y - x).values()))
    na, nb = {n.GetNetname() for n in a.GetNetsByName().values()}, {n.GetNetname() for n in b.GetNetsByName().values()}
    if na != nb:
        r["netlist"] = dict(removed=sorted(na - nb)[:20], added=sorted(nb - na)[:20])
    return dict(r)


ALLOWED = dict(review=set(), label={"silk_reference", "silk_board"}, placement={"silk_reference", "silk_board", "placement"},
               rebalance={"silk_reference", "silk_board", "placement"},
               grow={"silk_reference", "silk_board", "placement", "outline", "zones", "other_drawings"})


def enforce(d, mode, allow_side=False):
    """List of changes the mode does not allow. Empty list = the result may be promoted as this mode."""
    bad = [k for k in d if k not in ALLOWED[mode]]
    if mode == "placement" and not allow_side:
        bad += [f"side change {m['ref']}" for m in d.get("placement", []) if m["side"]]
    return bad


def summary(d):
    out = {}
    for k, v in d.items():
        out[k] = len(v) if isinstance(v, list) else v
    pl = d.get("placement", [])
    if pl:
        out["placement"] = dict(parts=len(pl), moved=sum(m["distance"] > .001 for m in pl), rotated=sum(m["rotated"] for m in pl), side=sum(m["side"] for m in pl),
                                total_mm=round(sum(m["distance"] for m in pl), 2), max_mm=max(m["distance"] for m in pl))
    return out


if __name__ == "__main__":
    A = sys.argv
    arg = lambda k: A[A.index(k) + 1] if k in A else None
    d = diff(pcbnew.LoadBoard(A[1]), pcbnew.LoadBoard(A[2]))
    print(json.dumps(summary(d), indent=1))
    for m in d.get("placement", [])[:80]:
        print(f"  {m['ref']:9} {m['before']} -> {m['after']}  {m['distance']} mm{'  SIDE' if m['side'] else ''}{'  ROT' if m['rotated'] else ''}")
    bad = enforce(d, arg("--mode")) if arg("--mode") else []
    if bad:
        print("NOT ALLOWED in mode", arg("--mode"), bad[:30])
    if arg("--json"):
        json.dump(d, open(arg("--json"), "w"), indent=1, default=str)
    sys.exit(1 if bad else 0)
