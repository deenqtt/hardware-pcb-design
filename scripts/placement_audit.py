#!/usr/bin/env python3
"""Local density, placement spacing and before/after comparison. Works on any KiCad board.

  placement_audit.py BOARD [--window 10] [--map OUT.png]      density per window and side, tight gaps, parts without a 3D model
  placement_audit.py BEFORE --against AFTER [--report R.json]  what changed: parts, nets, outline, copper, labels; every connection that got longer; density of both

The density map gives the order of inspection. A high value alone is no reason to move a part."""
import json, os, sys
import numpy as np
import pcbnew
from silk_refdes import body, box, function_texts, glyphs, ink, mm, nm, prefix, rgap, screw, silk_layer

G = .1


def raster(b, back):
    e = box(b.GetBoardEdgesBoundingBox())
    n = int((e[3] - e[1]) / G) + 1, int((e[2] - e[0]) / G) + 1
    parts, text = np.zeros(n, np.float32), np.zeros(n, np.float32)
    def fill(m, q):
        m[max(0, round((q[1] - e[1]) / G)):max(0, round((q[3] - e[1]) / G)), max(0, round((q[0] - e[0]) / G)):max(0, round((q[2] - e[0]) / G))] = 1
    for f in b.GetFootprints():
        if f.IsFlipped() == back or screw(f):
            fill(parts, body(f))
        else:
            for p in f.Pads():
                if p.HasHole():
                    fill(parts, box(p.GetBoundingBox()))
        t = f.Reference()
        if t.IsVisible() and t.GetLayer() == silk_layer(back):
            fill(text, ink(t))
    for t in function_texts(b):
        if t.GetLayer() == silk_layer(back):
            fill(text, ink(t))
    return e, parts, text


def density(b, window=10.0, step=2.5):
    """Share of each window covered by parts and by labels. Windows overlap; size and step belong to the result."""
    out = {}
    w, s = round(window / G), round(step / G)
    for back in (False, True):
        e, P, T = raster(b, back)
        I = [np.pad(m.cumsum(0).cumsum(1), ((1, 0), (1, 0))) for m in (P.astype(float), T.astype(float))]
        ys, xs = np.arange(0, max(1, P.shape[0] - w), s), np.arange(0, max(1, P.shape[1] - w), s)
        Y, X = np.meshgrid(ys, xs, indexing="ij")
        y2, x2 = np.minimum(Y + w, P.shape[0]), np.minimum(X + w, P.shape[1])
        p, t = [(m[y2, x2] - m[Y, x2] - m[y2, X] + m[Y, X]) / (w * w) for m in I]
        k = np.argsort(-(p + t), axis=None)
        top = []
        for i in k:
            y, x = np.unravel_index(i, p.shape)
            c = (e[0] + X[y, x] * G + window / 2, e[1] + Y[y, x] * G + window / 2)
            if all(max(abs(c[0] - q[0]), abs(c[1] - q[1])) >= window for q in top):
                top.append((round(c[0], 1), round(c[1], 1), round(float(p[y, x]), 2), round(float(t[y, x]), 2)))
            if len(top) == 6:
                break
        out["bottom" if back else "top"] = dict(board_parts=round(float(P.mean()), 3), board_text=round(float(T.mean()), 3), p95=round(float(np.percentile(p + t, 95)), 2), max=round(float((p + t).max()), 2),
                                                crowded_share=round(float((p + t > .6).mean()), 3), hottest=top, grid=(p + t))
    return out


def gaps(b):
    r = []
    for back in (False, True):
        F = [(f.GetReference(), box(f.GetCourtyard(pcbnew.B_CrtYd if back else pcbnew.F_CrtYd).BBox())) for f in b.GetFootprints() if f.IsFlipped() == back and f.GetCourtyard(pcbnew.B_CrtYd if back else pcbnew.F_CrtYd).OutlineCount()]
        for i, (n, q) in enumerate(F):
            m = min(((rgap(q, v), k) for j, (k, v) in enumerate(F) if j != i), default=(9, ""))
            r.append((round(m[0], 2), n, m[1]))
    r.sort()
    g = np.array([v[0] for v in r])
    return dict(below_0_1=int((g < .099).sum()), below_0_25=int((g < .249).sum()), below_0_5=int((g < .499).sum()), parts=len(g), median=round(float(np.median(g)), 2), tightest=r[:12])


def models(b):
    """Parts whose height cannot be judged from the 3D view. Collisions there stay UNVERIFIED."""
    out = []
    for f in b.GetFootprints():
        if screw(f) or f.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_POS_FILES:
            continue
        ok = False
        for m in f.Models():
            p = m.m_Filename
            for k in ("KICAD10_3DMODEL_DIR", "KICAD9_3DMODEL_DIR", "KICAD8_3DMODEL_DIR"):
                p = p.replace("${%s}" % k, os.environ.get(k, "/usr/share/kicad/3dmodels"))
            p = p.replace("${KIPRJMOD}", os.environ.get("KIPRJMOD") or os.path.dirname(os.path.abspath(b.GetFileName())))
            ok |= any(os.path.exists(os.path.splitext(p)[0] + x) for x in (os.path.splitext(p)[1], ".step", ".stp", ".wrl"))
        if not ok:
            out.append(f.GetReference())
    return sorted(out)


def compare(a, b):
    """Short form of board_diff.diff (kept for older callers). Parts are matched by stable identity, reported by reference."""
    from board_diff import ident
    IA, IB = ident(a), ident(b)
    A, B = {IB[k].GetReference(): IA[k] for k in IA if k in IB}, {IB[k].GetReference(): IB[k] for k in IA if k in IB}
    A.update({f.GetReference(): f for k, f in IA.items() if k not in IB}); B.update({f.GetReference(): f for k, f in IB.items() if k not in IA})
    moved, turned, side, fp, nets, text = [], [], [], [], [], []
    for r in sorted(set(A) & set(B)):
        f, g = A[r], B[r]
        d = np.hypot(mm(f.GetPosition().x - g.GetPosition().x), mm(f.GetPosition().y - g.GetPosition().y))
        if d > .001: moved.append((r, round(float(d), 2)))
        if (f.GetOrientationDegrees() - g.GetOrientationDegrees()) % 360 > .01: turned.append(r)
        if f.IsFlipped() != g.IsFlipped(): side.append(r)
        if f.GetFPIDAsString() != g.GetFPIDAsString(): fp.append(r)
        if sorted((p.GetNumber(), p.GetNetname()) for p in f.Pads()) != sorted((p.GetNumber(), p.GetNetname()) for p in g.Pads()): nets.append(r)
        t, u = f.Reference(), g.Reference()
        k = [(t_.IsVisible(), round(mm(t_.GetPosition().x - h.GetPosition().x), 3), round(mm(t_.GetPosition().y - h.GetPosition().y), 3), round(t_.GetTextAngleDegrees()) % 360, t_.GetTextHeight()) for t_, h in ((t, f), (u, g))]
        if k[0] != k[1]: text.append(r)
    e = lambda x: box(x.GetBoardEdgesBoundingBox())
    cu = lambda x: sorted((t.GetClass(), t.GetStart().x, t.GetStart().y, t.GetEnd().x, t.GetEnd().y, t.GetNetname()) for t in x.GetTracks())
    return dict(added=sorted(set(B) - set(A)), removed=sorted(set(A) - set(B)), moved=moved, turned=turned, other_side=side, footprint=fp, nets=nets, outline=e(a) != e(b), copper=cu(a) != cu(b), labels_changed=text)


def links(b, plane=14):
    """Electrical distances of one board. nets: wire length per signal net. caps: capacitor pad to the nearest IC pin on the same net, supply nets included."""
    N = {}
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() and not p.GetNetname().startswith("unconnected"):
                N.setdefault(p.GetNetname(), []).append((mm(p.GetPosition().x), mm(p.GetPosition().y), f.GetReference(), f.GetPadCount()))
    nets, caps = {}, {}
    for n, P in N.items():
        if len(P) <= plane:
            q, t = P[1:], 0.0
            near = {i: abs(v[0] - P[0][0]) + abs(v[1] - P[0][1]) for i, v in enumerate(q)}
            while near:
                i = min(near, key=near.get); t += near.pop(i)
                for j in near:
                    near[j] = min(near[j], abs(q[i][0] - q[j][0]) + abs(q[i][1] - q[j][1]))
            nets[n] = t
        ics = [v for v in P if prefix(v[2]) in ("U", "IC")]
        if len(ics) and max(len({v[2] for v in ics}), 1) < 12:
            for v in P:
                if prefix(v[2]) == "C":
                    d = min((abs(v[0] - u[0]) + abs(v[1] - u[1]), u[2]) for u in ics)
                    if v[2] not in caps or d[0] < caps[v[2]][0]:
                        caps[v[2]] = d
    return nets, caps


def longer(a, b, limit=2.0):
    """Every connection that got longer. A pass or fail limit hides a loss that stays inside the limit; this list does not."""
    (n0, c0), (n1, c1) = links(a), links(b)
    net = sorted(((round(n1[n] - n0[n], 1), n.split("/")[-1], round(n0[n], 1), round(n1[n], 1)) for n in n0 if n in n1 and n1[n] - n0[n] > limit), reverse=True)
    cap = sorted(((round(c1[c][0] - c0[c][0], 1), c, c1[c][1], round(c0[c][0], 1), round(c1[c][0], 1)) for c in c0 if c in c1 and c1[c][0] - c0[c][0] > limit / 2), reverse=True)
    return dict(total=(round(sum(n0.values())), round(sum(n1.values()))), longer_nets=net, shorter_nets=sum(n0[n] - n1[n] > limit for n in n0 if n in n1), capacitors_farther=cap)


def draw(path, sides, window):
    import cv2
    ims = []
    for n in ("top", "bottom"):
        g = np.clip(sides[n]["grid"], 0, 1)
        g = g[:, ::-1] if n == "bottom" else g
        im = cv2.applyColorMap(cv2.resize((g * 255).astype(np.uint8), None, fx=18, fy=18, interpolation=cv2.INTER_NEAREST), cv2.COLORMAP_VIRIDIS)
        cv2.putText(im, f"{n} max {sides[n]['max']:.2f}", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 1, cv2.LINE_AA)
        ims.append(im)
    cv2.imwrite(path, np.hstack([ims[0], np.zeros((ims[0].shape[0], 12, 3), np.uint8), ims[1]]))


def audit(b, w):
    return dict(window_mm=w, density=density(b, w), gaps=gaps(b), height_unverified=models(b))


def show(a):
    for s, d in a["density"].items():
        print(f"  {s:6} parts {d['board_parts']:.0%} text {d['board_text']:.1%} | window max {d['max']:.2f} p95 {d['p95']:.2f} | windows above 0.6: {d['crowded_share']:.1%} | hottest (x, y, parts, text) {d['hottest'][:4]}")
    print("  gaps", a["gaps"])
    print("  height not verifiable, no 3D model:", a["height_unverified"])


if __name__ == "__main__":
    A = sys.argv
    arg = lambda k, d=None: A[A.index(k) + 1] if k in A else d
    w = float(arg("--window", 10))
    a = pcbnew.LoadBoard(A[1])
    res = dict(before=audit(a, w)); show(res["before"])
    if arg("--against"):
        b = pcbnew.LoadBoard(arg("--against"))
        res["after"] = audit(b, w); show(res["after"])
        res["change"] = compare(a, b)
        res["electrical"] = longer(a, b)
        print("  electrical", res["electrical"])
        print("  change", {k: (len(v), v[:40]) if isinstance(v, list) else v for k, v in res["change"].items()})
    if arg("--map"):
        draw(arg("--map"), res.get("after", res["before"])["density"], w)
    if arg("--report"):
        json.dump(res, open(arg("--report"), "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
