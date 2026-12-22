#!/usr/bin/env python3
"""Grow the board outline and spread the placement, when the crowded side cannot reach its target by moving parts.

Use after rebalance.py reports `grow_needed` (cover of the crowded side with the parts that must stay). Before routing
only: a board with tracks is refused (routes would have to be redone anyway).

How every item moves (scale s about the outline centre c; per axis):
  - outline (Edge.Cuts) and copper zones: every vertex scaled
  - rule areas (isolation bands): centre line scaled, width kept (never narrower, never wider: a wider band runs into
    the pads of parts that straddle it)
  - edge-bound parts: courtyard within `edge_bind` (1 mm) of an edge or across it, or a LOCKED part (connector,
    switch; not a screw hole) within `edge_lock` (5 mm): keep their distance to that edge; along it they scale
  - attached parts: small CRITICAL or RESTRICTED parts (decoupling, crystal load caps, TVS at a terminal, bulk caps) move
    exactly like the larger part they serve: the nearest part with a shared net, at least `anchor_ratio` times larger,
    within `anchor_reach` mm. Their distance to it never changes
  - every other part: position scaled (gaps grow by about (s - 1) x pitch)
  - board drawings (logo, texts) keep their size, their centre is scaled
Then refine (fixes any new conflict) and the label engine run as usual; layout.py measures the result.

   python3 grow.py board.kicad_pcb --scale 1.12 [--config cfg.json] [--netlist x.net] --write out.kicad_pcb
   python3 grow.py board.kicad_pcb --target 0.45 ...      (scale from the crowded side's cover)
Config: {"grow": {"edge_bind": 1.0, "anchor_reach": 5.0, "anchor_ratio": 3.0, "max_scale": 1.5}}
"""
import json, sys
import numpy as np
import pcbnew
from silk_refdes import mm, nm
from classify import classify
from board_diff import require_unrouted
from placement_refine import Board, RULES as PRULES, boxes_dist

RULES = dict(edge_bind=1.0, edge_lock=5.0, anchor_reach=5.0, anchor_ratio=3.0, anchor_area=12.0, max_scale=1.5,
             anchor_mobility=("CRITICAL", "RESTRICTED"))


def scale_for(cover, target):
    """Uniform scale that brings a cover share to the target (areas scale with s^2)."""
    return float(np.sqrt(cover / target)) if cover > target else 1.0


def grow(b, s, cls=None, cfg=None, netfile=None, verbose=True):
    """Scale board b in place by s (float, or (sx, sy)). Returns a log of every part move."""
    cfg = cfg or {}
    R = {**RULES, **cfg.get("grow", {})}
    sx, sy = (s, s) if np.isscalar(s) else s
    if max(sx, sy) > R["max_scale"] or min(sx, sy) < 1.0:
        raise ValueError(f"scale {sx}, {sy} outside 1.0 .. {R['max_scale']}")
    require_unrouted(b)
    if sx != sy and any(
        isinstance(drawing, pcbnew.PCB_SHAPE)
        and drawing.GetLayer() == pcbnew.Edge_Cuts
        and drawing.GetShape() in (pcbnew.SHAPE_T_CIRCLE, pcbnew.SHAPE_T_ARC)
        for drawing in b.GetDrawings()
    ):
        raise ValueError("Board outlines with circles or arcs require uniform growth.")
    cls = cls or classify(b, netfile, cfg)
    PR = {**PRULES, **cfg.get("placement", {})}
    PR["weights"] = {**PRULES["weights"], **cfg.get("placement", {}).get("weights", {})}
    B = Board(b, cls, PR, cfg)
    e = np.array(B.e, float)
    c = np.array([(e[0] + e[2]) / 2, (e[1] + e[3]) / 2])
    S = np.array([sx, sy])
    ne = np.array([c[0] + (e[0] - c[0]) * sx, c[1] + (e[1] - c[1]) * sy, c[0] + (e[2] - c[0]) * sx, c[1] + (e[3] - c[1]) * sy])
    P = lambda p: c + (np.asarray(p, float) - c) * S                       # scaled point
    n = len(B.refs)
    Q = B.absq(np.arange(n))
    area = (Q[:, 2] - Q[:, 0]) * (Q[:, 3] - Q[:, 1])

    # 1. per-part displacement: edge-bound axes keep the edge distance, the rest scales
    d = np.zeros((n, 2)); how = [""] * n
    for i in range(n):
        new = P(B.xy[i]); why = []
        lock = cls.get(B.refs[i], {}).get("mobility") == "LOCKED" and not B.is_screw[i]
        for ax, (lo, hi) in enumerate(((0, 2), (1, 3))):
            bind = R["edge_lock"] if lock else R["edge_bind"]
            if Q[i, lo] - e[lo] <= bind:
                new[ax] = B.xy[i, ax] + (ne[lo] - e[lo]); why.append("min edge " + "xy"[ax])
            elif e[hi] - Q[i, hi] <= bind:
                new[ax] = B.xy[i, ax] + (ne[hi] - e[hi]); why.append("max edge " + "xy"[ax])
        d[i] = new - B.xy[i]
        how[i] = ("edge-bound (" + ", ".join(why) + ")") if why else "scaled"
    # 2. attached parts follow the part they serve
    nets = {r: {nn for _, _, nn in B.pads[r] if nn} for r in B.refs}
    for i, r in enumerate(B.refs):
        if how[i] != "scaled" or cls.get(r, {}).get("mobility") not in R["anchor_mobility"] or area[i] > R["anchor_area"]:
            continue
        best = None
        for j, o in enumerate(B.refs):
            if j == i or area[j] < R["anchor_ratio"] * area[i] or not (nets[r] & nets[o]) or B.is_screw[j]:
                continue
            g = float(boxes_dist(Q[j:j + 1], *[np.array([v]) for v in Q[i]])[0][0, 0])
            if g <= R["anchor_reach"] and (best is None or g < best[0]):
                best = (g, j)
        if best:
            j = best[1]
            d[i] = d[j]; how[i] = f"attached to {B.refs[j]} ({best[0]:.2f} mm, shared net)"
    # 2b. proximity rules (config `proximity`: [{a: "C201.1", b: "U201.6", max: 4}]): the looser part of each pair
    #     moves exactly like the other, so the pad distance does not change. Chains (cap -> crystal -> MCU) resolve
    #     in order. Found on the first real run: scaling stretched TVS-to-terminal 7 -> 11 mm, crystal 8 -> 8.8 mm.
    fixity = lambda k: (cls.get(B.refs[k], {}).get("mobility") == "LOCKED", how[k] != "scaled", area[k])
    # every part joined by proximity rules moves as one block, like its most fixed member (one anchor per part is not
    # enough: a part in two rules would follow one and stretch the other)
    par = {}

    def root(k):
        while par.get(k, k) != k:
            k = par[k]
        return k
    for rule in cfg.get("proximity", []):
        ra, rb = rule["a"].split(".")[0], rule["b"].split(".")[0]
        if ra != rb and ra in B.ix and rb in B.ix:
            x_, y_ = root(B.ix[ra]), root(B.ix[rb])
            if x_ != y_:
                par[x_] = y_
    groups = {}
    for k in {k for k in par} | set(par.values()):
        groups.setdefault(root(k), []).append(k)
    for g in groups.values():
        g = sorted(set(g))
        locked = [k for k in g if cls.get(B.refs[k], {}).get("mobility") == "LOCKED"]
        lead = max(g, key=fixity)
        if len({tuple(np.round(d[k], 6)) for k in locked}) > 1:
            # two locked members that move differently (e.g. two connectors on opposite edges): keep each locked part,
            # the rest follows the largest locked part; prox_bad below reports what is left over
            pass
        for k in g:
            if k != lead and cls.get(B.refs[k], {}).get("mobility") != "LOCKED":
                d[k] = d[lead]; how[k] = f"attached to {B.refs[lead]} (proximity group of {len(g)})"

    pad0 = {}                      # pad positions before any move (read once: parts move below)
    for rule in cfg.get("proximity", []):
        for k_ in (rule["a"], rule["b"]):
            ref_, num_ = k_.split(".")
            if ref_ in B.ix and k_ not in pad0:
                pd = B.F[ref_].FindPadByNumber(num_)
                if pd is None:
                    raise ValueError(f"proximity rule names a missing pad {k_}")
                pad0[k_] = (mm(pd.GetPosition().x), mm(pd.GetPosition().y))

    def pad_xy(ref, num, dx=0.0, dy=0.0):
        x, y = pad0[f"{ref}.{num}"]
        return x + dx, y + dy

    def prox_bad(moved=None):
        """Proximity rules over their limit, with each part displaced by d (and `moved` = {ref: (dx, dy)} on top)."""
        out = []
        for rule in cfg.get("proximity", []):
            (ra, pa), (rb, pb) = rule["a"].split("."), rule["b"].split(".")
            if ra not in B.ix or rb not in B.ix:
                continue
            da = d[B.ix[ra]] + np.array((moved or {}).get(ra, (0, 0))); db = d[B.ix[rb]] + np.array((moved or {}).get(rb, (0, 0)))
            xa, ya = pad_xy(ra, pa, *da); xb, yb = pad_xy(rb, pb, *db)
            x0a, y0a = pad_xy(ra, pa); x0b, y0b = pad_xy(rb, pb)
            now, was = abs(xa - xb) + abs(ya - yb), abs(x0a - x0b) + abs(y0a - y0b)
            if now > rule["max"] + 1e-6 and now > was + 1e-6:
                out.append((rule["a"], rule["b"], round(now, 2), rule["max"]))
        return out
    # before: overlaps and pad copper in isolation bands (only NEW ones are fixed afterwards)
    def overlaps(BB):
        out = set()
        for sd in (False, True):
            I = [i for i in range(len(BB.refs)) if BB.side[i] == sd and not BB.is_screw[i]]
            if len(I) < 2:
                continue
            q = BB.absq(I)
            w = np.minimum(q[:, None, 2], q[None, :, 2]) - np.maximum(q[:, None, 0], q[None, :, 0])
            h = np.minimum(q[:, None, 3], q[None, :, 3]) - np.maximum(q[:, None, 1], q[None, :, 1])
            a_, c_ = np.nonzero(np.triu((w > 1e-6) & (h > 1e-6), 1))
            out |= {(BB.refs[I[x]], BB.refs[I[y]]) for x, y in zip(a_, c_)}
        return out

    def banned(BB, r, x=None, y=None):
        if not BB.areas:
            return 0.0
        from shapely.geometry import box as sbox
        x0, y0 = BB.xy[BB.ix[r]] if x is None else (x, y)
        return sum(sbox(x0 + q[0], y0 + q[1], x0 + q[2], y0 + q[3]).intersection(P_).area for q in BB.padbox[r] for _, P_ in BB.areas)
    ov0 = overlaps(B)
    band0 = {r: banned(B, r) for r in B.refs}
    # 3. apply to parts
    log = []
    for i, r in enumerate(B.refs):
        f = B.F[r]
        if np.hypot(*d[i]) < 1e-6:
            continue
        was_locked = f.IsLocked()
        f.SetLocked(False)
        f.Move(pcbnew.VECTOR2I(nm(float(d[i, 0])), nm(float(d[i, 1]))))
        f.SetLocked(was_locked)
        log.append(dict(ref=r, op="grow", role=cls.get(r, {}).get("role"), mobility=cls.get(r, {}).get("mobility"),
                        trigger=f"board grown x{sx:.3f} y{sy:.3f}; {how[i]}", before=[round(float(v), 3) for v in B.xy[i]],
                        after=[round(float(v), 3) for v in B.xy[i] + d[i]], side=[("B" if B.side[i] else "F")] * 2,
                        distance=round(float(np.hypot(*d[i])), 3)))
    # 4. outline, zones, drawings
    for dr in b.GetDrawings():
        if dr.GetLayer() == pcbnew.Edge_Cuts and isinstance(dr, pcbnew.PCB_SHAPE):
            t = dr.GetShape()
            if t in (pcbnew.SHAPE_T_RECT, pcbnew.SHAPE_T_SEGMENT):
                a, z = P(mm_pt(dr.GetStart())), P(mm_pt(dr.GetEnd()))
                dr.SetStart(vec(a)); dr.SetEnd(vec(z))
            elif t == pcbnew.SHAPE_T_ARC:
                dr.SetArcGeometry(vec(P(mm_pt(dr.GetStart()))), vec(P(mm_pt(dr.GetArcMid()))), vec(P(mm_pt(dr.GetEnd()))))
            elif t == pcbnew.SHAPE_T_CIRCLE:
                center = vec(P(mm_pt(dr.GetCenter())))
                endpoint = vec(P(mm_pt(dr.GetEnd())))
                dr.SetCenter(center)
                dr.SetEnd(endpoint)
            elif t == pcbnew.SHAPE_T_POLY:
                ps = dr.GetPolyShape()
                for k in range(ps.TotalVertices()):
                    ps.SetVertex(k, vec(P(mm_pt(ps.CVertex(k)))))
            else:
                raise ValueError(f"Edge.Cuts shape {dr.GetShapeStr()} not handled")
        else:
            bb = dr.GetBoundingBox()
            m0 = np.array([mm(bb.GetCenter().x), mm(bb.GetCenter().y)])
            dd = P(m0) - m0
            dr.Move(pcbnew.VECTOR2I(nm(float(dd[0])), nm(float(dd[1]))))
    for z in b.Zones():
        o = z.Outline()
        if z.GetIsRuleArea():
            band(z, P, sx, sy, ne)
            continue
        for k in range(o.TotalVertices()):
            o.SetVertex(k, vec(P(mm_pt(o.CVertex(k)))))
    # 5. settle: a NEW overlap or NEW pad copper in a band is fixed by moving the smaller movable part of it to the
    #    nearest legal spot (gap >= gap_floor to all, no overlap, no new band copper), else reported
    B2 = Board(b, cls, PR, cfg)
    bad = set()
    for x, y in overlaps(B2) - ov0:
        k = min((x, y), key=lambda r: (cls.get(r, {}).get("mobility") == "LOCKED", (lambda q: (q[2] - q[0]) * (q[3] - q[1]))(B2.absq(B2.ix[r])[0])))
        bad.add(k)
    bad |= {r for r in B2.refs if banned(B2, r) > band0.get(r, 0) + 1e-9}
    unresolved = []
    extra = {}                     # settle moves on top of d, for the proximity check (pads are read before the move)
    steps = np.arange(-1.5, 1.5 + 1e-9, .05)
    for r in sorted(bad):
        i = B2.ix[r]
        if cls.get(r, {}).get("mobility") == "LOCKED":
            unresolved.append(r); continue
        x0, y0 = B2.xy[i]
        X, Y = np.meshgrid(x0 + steps, y0 + steps); X, Y = X.ravel(), Y.ravel()
        o = np.argsort(np.hypot(X - x0, Y - y0), kind="stable"); X, Y = X[o], Y[o]
        c_ = B2.cy[i]; L, T, Rr, Bm = X + c_[0], Y + c_[1], X + c_[2], Y + c_[3]
        others = [j for j in range(len(B2.refs)) if j != i and B2.side[j] == B2.side[i] and not B2.is_screw[j]]
        Qo = B2.absq(others)
        dd, _ = boxes_dist(Qo, L, T, Rr, Bm)
        inter = (np.minimum(Qo[:, 2:3], Rr[None]) > np.maximum(Qo[:, 0:1], L[None])) & (np.minimum(Qo[:, 3:4], Bm[None]) > np.maximum(Qo[:, 1:2], T[None]))
        m = ((dd >= PR["gap_floor"]) & ~inter).all(0)
        if len(B2.washer):
            m &= (boxes_dist(B2.washer, L, T, Rr, Bm)[0] >= .2).all(0)
        took = None
        for k in np.nonzero(m)[0]:
            if banned(B2, r, X[k], Y[k]) <= band0.get(r, 0) + 1e-9 and \
                    len(prox_bad({**extra, r: (X[k] - x0, Y[k] - y0)})) <= len(prox_bad(extra)):
                took = k; break
        if took is None:
            unresolved.append(r); continue
        dx, dy = X[took] - x0, Y[took] - y0
        f = B2.F[r]; lk = f.IsLocked(); f.SetLocked(False)
        f.Move(pcbnew.VECTOR2I(nm(float(dx)), nm(float(dy)))); f.SetLocked(lk)
        B2.xy[i] = X[took], Y[took]
        extra[r] = (dx, dy)
        log.append(dict(ref=r, op="grow-settle", role=cls.get(r, {}).get("role"), mobility=cls.get(r, {}).get("mobility"),
                        trigger="after growth: new courtyard overlap or new pad copper in an isolation band",
                        before=[round(float(x0), 3), round(float(y0), 3)], after=[round(float(X[took]), 3), round(float(Y[took]), 3)],
                        side=[("B" if B2.side[i] else "F")] * 2, distance=round(float(np.hypot(dx, dy)), 3)))
    if verbose:
        print("settled", sum(m["op"] == "grow-settle" for m in log), "unresolved", unresolved)
        kinds = {}
        for m in log:
            k = m["trigger"].split("; ")[1].split(" (")[0] if "; " in m["trigger"] else m["op"]
            kinds[k] = kinds.get(k, 0) + 1
        print(f"outline {e[2] - e[0]:.1f} x {e[3] - e[1]:.1f} -> {ne[2] - ne[0]:.1f} x {ne[3] - ne[1]:.1f} mm; parts {kinds}")
    bounds = b.GetBoardEdgesBoundingBox()
    b._grow = dict(proximity_over=prox_bad(extra), settled=sum(m["op"] == "grow-settle" for m in log), unresolved=unresolved, scale=[sx, sy], outline_before=[round(e[2] - e[0], 2), round(e[3] - e[1], 2)], outline_after=[round(mm(bounds.GetWidth()), 2), round(mm(bounds.GetHeight()), 2)])
    return log


def band(z, P, sx, sy, ne):
    """Rule area (isolation band): its centre line follows the growth, its width does NOT. Scaling the polygon would
    widen the band by s and push it into the pads of parts that straddle it (seen: a Y capacitor). Width w = 2 A / perimeter
    (thin strip); the scaled polygon is shrunk back by (s - 1) w / 2, except in a ring at the board edge so the band
    still reaches the edge."""
    from shapely.geometry import Polygon, box as sbox
    o = z.Outline()
    out = []
    for k in range(o.OutlineCount()):
        ch = o.Outline(k)
        pts = [mm_pt(ch.CPoint(j)) for j in range(ch.PointCount())]
        poly = Polygon(pts)
        w = 2 * poly.area / poly.length
        sc = Polygon([P(p) for p in pts])
        k_ = (max(sx, sy) - 1) * w / 2
        inner = sc.buffer(-k_, join_style=2)
        brd = sbox(*ne)
        ring = brd.difference(brd.buffer(-(k_ + .05), join_style=2))
        res = inner.union(sc.intersection(ring))
        res = max(getattr(res, "geoms", [res]), key=lambda g: g.area).simplify(.001)
        out.append(list(res.exterior.coords)[:-1])
    o.RemoveAllContours()
    for pts in out:
        o.NewOutline()
        for x, y in pts:
            o.Append(nm(float(x)), nm(float(y)))


def mm_pt(v):
    return np.array([mm(v.x), mm(v.y)])


def vec(p):
    return pcbnew.VECTOR2I(nm(float(p[0])), nm(float(p[1])))


if __name__ == "__main__":
    A = sys.argv
    arg = lambda k: A[A.index(k) + 1] if k in A else None
    b = pcbnew.LoadBoard(A[1])
    cfg = json.load(open(arg("--config"))) if arg("--config") else {}
    s = float(arg("--scale")) if arg("--scale") else None
    if s is None:
        from density import analyse
        cls = classify(b, arg("--netlist"), cfg)
        dn = analyse(b, cls, cfg)
        cov = max(v["cover"]["courtyard"] for v in dn.values())
        s = scale_for(cov, float(arg("--target") or .45))
    grow(b, s, cfg=cfg, netfile=arg("--netlist"))
    if arg("--write"):
        pcbnew.SaveBoard(arg("--write"), b, True)
