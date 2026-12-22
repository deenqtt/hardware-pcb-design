#!/usr/bin/env python3
"""Local density of a KiCad board, per side and per layer, at several window sizes, with the likely cause of each
crowded window. Works on any board.

  density.py BOARD [--netlist X.net] [--config C.json] [--map OUT.png] [--json OUT]

Layers are rasterised at 0.1 mm, so overlapping shapes count once (union area):
  courtyard  union of courtyards on that side                       (assembly and rework room)
  body       fab outline and pads                                    (what is visible after assembly)
  pad        copper pads on that side, through-hole pads on both
  text       real letter shapes of references and silk texts        (silkscreen clutter)
  free       distance to the nearest courtyard, hole or edge band   (unused room; radius in mm)

A window is crowded when its courtyard cover is above max(floor, the board's own percentile): thresholds are
calibrated on the board, the floor is a configurable lower bound. Cause of a crowded window, from the mobility class
(classify.py) of the parts in it:
  mechanical   LOCKED parts own most of it (connectors, holes, panel parts): accepted, not a placement fault
  electrical   CRITICAL parts own most of it (decoupling at pins, clock, feedback): required density
  placement    movable parts own most of it and free room exists within reach: candidate for placement_refine.py
  labeling     text cover is high where parts are not: candidate for the label engine
  mixed        none of the above dominates: accepted, reported
A high value alone is no reason to move a part."""
import json, math, sys
import numpy as np
import pcbnew
from silk_refdes import body, box, function_texts, glyphs, mm, screw, silk_layer
from classify import classify

G = .1
RULES = dict(scales=[5.0, 10.0, 20.0], step=.25, percentile=90, floor=.04, text_floor=.10, relief=1.5, reach=5.0, dominant=.5, movable=.4, gap=.5)
MOB = ("LOCKED", "CRITICAL", "RESTRICTED", "PREFERRED_POSITION", "FLEXIBLE")


class Grid:
    def __init__(s, b):
        e = box(b.GetBoardEdgesBoundingBox())
        s.e, s.shape = e, (int((e[3] - e[1]) / G) + 1, int((e[2] - e[0]) / G) + 1)

    def rect(s, m, q, v=1):
        e = s.e
        y0, y1 = max(0, int(round((q[1] - e[1]) / G))), max(0, int(round((q[3] - e[1]) / G)))
        x0, x1 = max(0, int(round((q[0] - e[0]) / G))), max(0, int(round((q[2] - e[0]) / G)))
        m[y0:y1, x0:x1] = v

    def poly(s, m, ps, v=1):
        import cv2
        for i in range(ps.OutlineCount()):
            o = ps.Outline(i)
            pts = np.array([[(mm(o.CPoint(k).x) - s.e[0]) / G, (mm(o.CPoint(k).y) - s.e[1]) / G] for k in range(o.PointCount())], np.float32)
            if len(pts) >= 3:
                cv2.fillPoly(m, [np.round(pts).astype(np.int32)], v)
            for h in range(ps.HoleCount(i)):
                hp = ps.Hole(i, h)
                pts = np.array([[(mm(hp.CPoint(k).x) - s.e[0]) / G, (mm(hp.CPoint(k).y) - s.e[1]) / G] for k in range(hp.PointCount())], np.float32)
                if len(pts) >= 3:
                    cv2.fillPoly(m, [np.round(pts).astype(np.int32)], 0)


def layers(b, back, cls, gap=.5):
    import cv2
    g = Grid(b)
    L = {k: np.zeros(g.shape, np.uint8) for k in ("courtyard", "body", "pad", "text", "pinch")}
    near = np.zeros(g.shape, np.uint8)
    r = max(1, int(round(gap / 2 / G)))
    kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    own = {k: np.zeros(g.shape, np.uint8) for k in MOB}
    lay = pcbnew.B_CrtYd if back else pcbnew.F_CrtYd
    for f in b.GetFootprints():
        mine = f.IsFlipped() == back
        if mine or screw(f):
            cy = f.GetCourtyard(lay) if mine else None
            tmp = np.zeros(g.shape, np.uint8)
            if cy is not None and cy.OutlineCount():
                g.poly(tmp, cy)
            else:
                g.rect(tmp, body(f))
            L["courtyard"] |= tmp
            near += cv2.dilate(tmp, kern) > 0               # pixels within gap/2 of this courtyard
            m = cls.get(f.GetReference(), {}).get("mobility", "RESTRICTED")
            own[m] |= tmp
            g.rect(L["body"], body(f))
        for p in f.Pads():
            if mine or p.HasHole():
                g.rect(L["pad"], box(p.GetBoundingBox()))
        t = f.Reference()
        if t.IsVisible() and t.GetLayer() == silk_layer(back):
            g.poly(L["text"], glyphs(t))
    for d in b.GetDrawings():
        if d.GetLayer() == silk_layer(back) and isinstance(d, pcbnew.PCB_TEXT):
            g.poly(L["text"], glyphs(d))
    L["pinch"] = (near >= 2).astype(np.uint8)          # two courtyards closer than gap: tight assembly and rework zone
    return g, L, own


def windows(m, w, s):
    I = np.pad(m.astype(np.float64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    ys, xs = np.arange(0, max(1, m.shape[0] - w + 1), s), np.arange(0, max(1, m.shape[1] - w + 1), s)
    Y, X = np.meshgrid(ys, xs, indexing="ij")
    y2, x2 = np.minimum(Y + w, m.shape[0]), np.minimum(X + w, m.shape[1])
    return (I[y2, x2] - I[Y, x2] - I[y2, X] + I[Y, X]) / (w * w), Y, X


def free_space(g, court, edge=.5):
    """Distance in mm from every free point to the nearest courtyard or edge band."""
    from scipy.ndimage import distance_transform_edt
    k = int(edge / G)
    occ = court.astype(bool).copy()
    occ[:k, :] = occ[-k:, :] = True
    occ[:, :k] = occ[:, -k:] = True
    return distance_transform_edt(~occ) * G


def analyse(b, cls=None, cfg=None):
    R = {**RULES, **(cfg or {}).get("density", {})}
    cls = cls if cls is not None else classify(b)
    out = {}
    for back in (False, True):
        side = "bottom" if back else "top"
        g, L, own = layers(b, back, cls, R["gap"])
        free = free_space(g, L["courtyard"])
        res = dict(cover={k: round(float(v.mean()), 3) for k, v in L.items()}, scales={}, hot=[], free_room=[])
        for w_mm in R["scales"]:
            w, s = int(w_mm / G), max(1, int(w_mm * R["step"] / G))
            st, grids = {}, {}
            for k, m in L.items():
                v, Y, X = windows(m, w, s)
                grids[k] = v
                st[k] = dict(p50=round(float(np.percentile(v, 50)), 3), p90=round(float(np.percentile(v, 90)), 3), p99=round(float(np.percentile(v, 99)), 3), max=round(float(v.max()), 3))
            res["scales"][w_mm] = st
            if w_mm == R["scales"][min(1, len(R["scales"]) - 1)]:
                import cv2
                res["map"] = .5 * cv2.blur(L["courtyard"].astype(np.float32), (w, w)) + 4 * cv2.blur(L["pinch"].astype(np.float32), (w, w)) + 2 * cv2.blur(L["text"].astype(np.float32), (w, w))
                res["origin"] = g.e
                share = {k: windows(m, w, s)[0] for k, m in own.items()}
                thr = max(R["floor"], float(np.percentile(grids["pinch"], R["percentile"])))
                tthr = max(R["text_floor"], float(np.percentile(grids["text"], R["percentile"])))
                order = np.argsort(-(grids["pinch"] / thr + grids["text"] / tthr), axis=None)
                taken = []
                for i in order:
                    y, x = np.unravel_index(i, grids["courtyard"].shape)
                    c = grids["pinch"][y, x]; t = grids["text"][y, x]
                    if c < thr and t < tthr:
                        break
                    cx, cy = g.e[0] + (X[y, x] + w / 2) * G, g.e[1] + (Y[y, x] + w / 2) * G
                    if any(abs(cx - a) < w_mm and abs(cy - b_) < w_mm for a, b_ in taken):
                        continue
                    taken.append((cx, cy))
                    tot = max(1e-9, sum(share[k][y, x] for k in MOB))
                    sh = {k: round(float(share[k][y, x] / tot), 2) for k in MOB}
                    r0 = int(R["reach"] / G)
                    ys_, xs_ = slice(max(0, Y[y, x] - r0), Y[y, x] + w + r0), slice(max(0, X[y, x] - r0), X[y, x] + w + r0)
                    relief = float(free[ys_, xs_].max())
                    movable = sh["FLEXIBLE"] + sh["PREFERRED_POSITION"] + sh["RESTRICTED"]
                    if c < thr:
                        cause = "labeling"
                    elif sh["LOCKED"] >= R["dominant"]:
                        cause = "mechanical"
                    elif sh["CRITICAL"] >= R["dominant"]:
                        cause = "electrical"
                    elif movable >= R["movable"] and relief >= R["relief"]:
                        cause = "placement"
                    elif t >= tthr and c < thr * 1.15:
                        cause = "labeling"
                    else:
                        cause = "mixed"
                    res["hot"].append(dict(x=round(cx, 1), y=round(cy, 1), window=w_mm, pinch=round(float(c), 3), courtyard=round(float(grids["courtyard"][y, x]), 2), text=round(float(t), 2), share=sh, free_radius_near=round(relief, 2), cause=cause))
                    if len(res["hot"]) >= 12:
                        break
                res["threshold"] = dict(pinch=round(thr, 3), text=round(tthr, 3))
        # largest unused room, separated
        f2 = free.copy()
        for _ in range(6):
            i = int(np.argmax(f2)); y, x = np.unravel_index(i, f2.shape); r = f2[y, x]
            if r < 1.0:
                break
            res["free_room"].append(dict(x=round(float(g.e[0] + x * G), 1), y=round(float(g.e[1] + y * G), 1), radius=round(float(r), 1)))
            k = int((r + 3) / G)
            f2[max(0, y - k):y + k, max(0, x - k):x + k] = 0
        res["free_share_r2"] = round(float((free >= 2.0).mean()), 3)
        out[side] = res
    return out


def draw(path, d):
    """Heat map per side at board scale (bottom mirrored, seen from below), crowded windows outlined by cause."""
    import cv2
    col = dict(mechanical=(190, 190, 190), electrical=(0, 165, 255), placement=(0, 0, 255), labeling=(255, 0, 255), mixed=(255, 255, 255))
    z, out = 6, []
    for side in ("top", "bottom"):
        dd = d[side]
        m = np.clip(dd["map"], 0, 1.2) / 1.2
        im = cv2.applyColorMap(cv2.resize((m * 255).astype(np.uint8), None, fx=z * G, fy=z * G, interpolation=cv2.INTER_AREA), cv2.COLORMAP_VIRIDIS)
        e, W = dd["origin"], im.shape[1]
        if side == "bottom":
            im = im[:, ::-1].copy()
        for h in dd["hot"]:
            w = h["window"] / 2
            x0, x1 = int((h["x"] - w - e[0]) * z), int((h["x"] + w - e[0]) * z)
            if side == "bottom":
                x0, x1 = W - x1, W - x0
            p0, p1 = (x0, int((h["y"] - w - e[1]) * z)), (x1, int((h["y"] + w - e[1]) * z))
            cv2.rectangle(im, p0, p1, col[h["cause"]], 2)
            cv2.putText(im, h["cause"][:5], (p0[0] + 3, p0[1] + 14), cv2.FONT_HERSHEY_SIMPLEX, .42, col[h["cause"]], 1, cv2.LINE_AA)
        cv2.putText(im, f"{side}: courtyard {dd['cover']['courtyard']:.0%}, text {dd['cover']['text']:.1%}, pinch threshold {dd['threshold']['pinch']:.3f}", (6, 16), cv2.FONT_HERSHEY_SIMPLEX, .45, (255, 255, 255), 1, cv2.LINE_AA)
        out.append(im)
    leg = np.zeros((26, out[0].shape[1] * 2 + 10, 3), np.uint8)
    x = 6
    for k, c in col.items():
        cv2.putText(leg, k, (x, 18), cv2.FONT_HERSHEY_SIMPLEX, .5, c, 1, cv2.LINE_AA); x += 110
    cv2.imwrite(path, np.vstack([np.hstack([out[0], np.zeros((out[0].shape[0], 10, 3), np.uint8), out[1]]), leg]))


def show(d):
    for side, v in d.items():
        print(f"{side}: cover {v['cover']}  threshold {v['threshold']}  free share r>=2mm {v['free_share_r2']:.0%}")
        for w, st in v["scales"].items():
            print(f"   {w:>4} mm  " + "  ".join(f"{k} p90 {x['p90']:.2f} max {x['max']:.2f}" for k, x in st.items()))
        for h in v["hot"]:
            print(f"   hot ({h['x']}, {h['y']}) pinch {h['pinch']:.3f} court {h['courtyard']:.2f} text {h['text']:.2f} -> {h['cause']:10} share L{h['share']['LOCKED']} C{h['share']['CRITICAL']} R{h['share']['RESTRICTED']} P{h['share']['PREFERRED_POSITION']} F{h['share']['FLEXIBLE']} free r {h['free_radius_near']}")
        print("   largest unused room", v["free_room"])


def strip(d):
    return {s: {k: v for k, v in x.items() if k not in ("map", "origin")} for s, x in d.items()}


if __name__ == "__main__":
    A = sys.argv
    arg = lambda k: A[A.index(k) + 1] if k in A else None
    cfg = json.load(open(arg("--config"))) if arg("--config") else {}
    b = pcbnew.LoadBoard(A[1])
    d = analyse(b, classify(b, arg("--netlist"), cfg), cfg)
    show(d)
    if arg("--map"):
        draw(arg("--map"), d)
    if arg("--json"):
        json.dump(strip(d), open(arg("--json"), "w"), indent=1)
