#!/usr/bin/env python3
"""Local placement repair of an accepted KiCad placement. Works on any board; nothing depends on a reference number.

  placement_refine.py BOARD --write OUT [--netlist X.net] [--config C.json] [--log MOVES.json]

A part moves only for a concrete, measured problem, and only when the move fixes that problem:
  trigger  courtyard gap below `gap_trigger`; or below `want` inside a crowded window that density.py blames on
           placement; or a label failure of that part (no room, ambiguous, merged, intruder)
  fix      the gap grows by `min_fix` or more, or the number of too-close neighbours drops, or the part gets a label
           slot it did not have. Shorter wire is welcome but is never the reason for a move.

Operations
  single   one part, translation only (no rotation, no side change), within its reach
  respace  a row of equal movable parts (same footprint and angle on one line) gets one uniform pitch, centred on the
           old row. Members of a row never move alone, so rows stay rows.

Hard rules (a candidate that breaks one is never scored)
  - mobility from classify.py: LOCKED and CRITICAL parts never move; reach and slack per class
  - courtyard: no overlap; no neighbour gap shrinks below min(its old value, gap_floor)
  - board edge, through-hole pads of the other side, screw washers, config keepouts: no new intrusion
  - rule areas that forbid tracks (isolation bands): pad copper area inside one may not grow, no pad path crosses one
  - every net of the part: minimum spanning length (Manhattan) grows by at most `slack` (by mobility, halved when
    the role is only inferred); the sum over the part by at most `total_slack`
  - a neighbour that has a free label slot keeps at least one
Soft objective, each term about 0..1, weights in RULES["weights"]:
  gap (missing gap to `want`), tight (neighbours closer than `want` / 4), label (no free slot), move (distance /
  reach), link (wire growth / slack). A move is taken when the objective drops by `min_gain` and the fix rule holds.
Deterministic. A part moves at most `max_moves` times and never back to a place it held."""
import json, sys
from collections import defaultdict
import numpy as np
import pcbnew
from silk_refdes import RULES as SILK, body, box, hit, ink, mm, nm, prefix, screw
from classify import classify
from board_diff import require_unrouted

RULES = dict(
    reach={"FLEXIBLE": 2.0, "PREFERRED_POSITION": 1.0, "RESTRICTED": .5},
    slack={"FLEXIBLE": 1.0, "PREFERRED_POSITION": .5, "RESTRICTED": .3},
    total_slack=1.5, step=.25, want=.5, gap_trigger=.25, gap_floor=.15, min_fix=.1, edge=3.0, tht_gap=1.0, plane=14,
    weights=dict(gap=3.0, tight=1.0, label=2.0, move=.5, link=1.0), min_gain=.3, rounds=4, max_moves=2, label_gap=.1,
    respace=True, row_reach=12.0)


def boxes_dist(Q, L, T, Rr, B):
    """Gap between every box in Q (n x 4) and every candidate rectangle (L, T, Rr, B arrays of m): (n, m)."""
    dx = np.maximum(0, np.maximum(Q[:, 0:1] - Rr[None], L[None] - Q[:, 2:3]))
    dy = np.maximum(0, np.maximum(Q[:, 1:2] - B[None], T[None] - Q[:, 3:4]))
    return np.hypot(dx, dy), (dx > 0) | (dy > 0)


class Board:
    """Geometry of all parts as arrays; positions change only through move()."""

    def __init__(s, b, cls, R, cfg):
        s.b, s.cls, s.R = b, cls, R
        s.e = box(b.GetBoardEdgesBoundingBox())
        s.F = {f.GetReference(): f for f in b.GetFootprints()}
        s.refs = sorted(s.F)
        s.ix = {r: i for i, r in enumerate(s.refs)}
        n = len(s.refs)
        s.side = np.array([s.F[r].IsFlipped() for r in s.refs])
        s.xy = np.array([[mm(s.F[r].GetPosition().x), mm(s.F[r].GetPosition().y)] for r in s.refs])
        s.cy, s.bd = np.zeros((n, 4)), np.zeros((n, 4))
        s.pads, s.tht, s.padbox = {}, [], {}
        for i, r in enumerate(s.refs):
            f, (x, y) = s.F[r], s.xy[i]
            c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
            q = box(c.BBox()) if c.OutlineCount() else body(f)
            s.cy[i] = q[0] - x, q[1] - y, q[2] - x, q[3] - y
            q = body(f)
            s.bd[i] = q[0] - x, q[1] - y, q[2] - x, q[3] - y
            s.pads[r] = [(mm(p.GetPosition().x) - x, mm(p.GetPosition().y) - y, p.GetNetname()) for p in f.Pads()]
            s.padbox[r] = [(lambda q: (q[0] - x, q[1] - y, q[2] - x, q[3] - y))(box(p.GetBoundingBox())) for p in f.Pads()]
            s.tht += [(i, (lambda q: (q[0] - x, q[1] - y, q[2] - x, q[3] - y))(box(p.GetBoundingBox()))) for p in f.Pads() if p.HasHole()]
        s.tht_rel = np.array([t for _, t in s.tht]).reshape(-1, 4)
        s.tht_of = np.array([i for i, _ in s.tht], int)
        s.is_screw = np.array([bool(screw(s.F[r])) for r in s.refs])
        s.washer = np.array([body(s.F[r]) for r in s.refs if screw(s.F[r])]).reshape(-1, 4)
        net = defaultdict(list)
        for r in s.refs:
            for k, (_, _, nn) in enumerate(s.pads[r]):
                if nn and not nn.startswith("unconnected"):
                    net[nn].append((r, k))
        s.net = {k: v for k, v in net.items() if 2 <= len(v) <= R["plane"]}
        s.nets_of = defaultdict(list)
        for k, v in s.net.items():
            for r in {o for o, _ in v}:
                s.nets_of[r].append(k)
        s.keep = [(k.get("side", "FB"), tuple(k["rect"]), k.get("reason", ""), k.get("packages")) for k in cfg.get("keepouts", [])]
        s.areas = []
        try:
            from shapely.geometry import Polygon
            for z in b.Zones():
                if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
                    o = z.Outline()
                    for k in range(o.OutlineCount()):
                        ch = o.Outline(k)
                        s.areas.append((z.GetZoneName(), Polygon([(mm(ch.CPoint(j).x), mm(ch.CPoint(j).y)) for j in range(ch.PointCount())])))
        except ImportError:
            pass
        s.lab = np.full((n, 4), np.nan)
        s.lab_back = np.zeros(n, bool)
        for i, r in enumerate(s.refs):
            t = s.F[r].Reference()
            if t.IsVisible():
                s.lab[i] = ink(t); s.lab_back[i] = t.GetLayer() == pcbnew.B_SilkS
        s.mov = {r for r in s.refs if s.cls.get(r, {}).get("mobility") in R["reach"] and prefix(r) != "FID"}

    def absq(s, idx):
        idx = np.atleast_1d(idx)
        return s.cy[idx] + np.hstack([s.xy[idx], s.xy[idx]])

    def near(s, i, X, Y, pad=3.0):
        """Indices of parts whose courtyard comes within pad of any candidate of part i."""
        c = s.cy[i]
        A = s.cy + np.hstack([s.xy, s.xy])
        x0, x1, y0, y1 = X.min() + c[0] - pad, X.max() + c[2] + pad, Y.min() + c[1] - pad, Y.max() + c[3] + pad
        m = (A[:, 2] > x0) & (A[:, 0] < x1) & (A[:, 3] > y0) & (A[:, 1] < y1)
        m[i] = False
        return np.nonzero(m)[0]

    def legal(s, i, X, Y, skip=()):
        R, c = s.R, s.cy[i]
        L, T, Rr, B = X + c[0], Y + c[1], X + c[2], Y + c[3]
        e = s.e
        oc = s.absq(i)[0]
        one = [np.array([v]) for v in oc]
        lim = min(R["edge"], oc[0] - e[0], oc[1] - e[1], e[2] - oc[2], e[3] - oc[3])
        m = (L - e[0] >= lim - 1e-6) & (T - e[1] >= lim - 1e-6) & (e[2] - Rr >= lim - 1e-6) & (e[3] - B >= lim - 1e-6)
        nb = [j for j in s.near(i, X, Y) if j not in skip]
        same = [j for j in nb if s.side[j] == s.side[i]]

        def keep_gap(Q, floor):
            """Gap may not drop below min(old, floor); overlap area may never grow (touching is gap 0, not a licence
            to overlap: seen when a part moved 0.5 mm into a neighbour it only touched)."""
            d, apart = boxes_dist(Q, L, T, Rr, B)
            od, oap = boxes_dist(Q, *one)
            old = np.where(oap[:, 0], od[:, 0], 0.0)
            ov = lambda l, t, r_, b_: np.maximum(0, np.minimum(Q[:, 2:3], r_[None]) - np.maximum(Q[:, 0:1], l[None])) * np.maximum(0, np.minimum(Q[:, 3:4], b_[None]) - np.maximum(Q[:, 1:2], t[None]))
            grow = ov(L, T, Rr, B) > ov(*one) + 1e-9
            return ~grow & (d >= np.minimum(old, floor)[:, None] - 1e-6)
        if same:
            m &= keep_gap(s.absq(same), R["gap_floor"]).all(0)
        other = np.isin(s.tht_of, [j for j in nb if s.side[j] != s.side[i]])
        if other.any():
            Q = s.tht_rel[other] + np.hstack([s.xy[s.tht_of[other]], s.xy[s.tht_of[other]]])
            m &= keep_gap(Q, R["tht_gap"]).all(0)
        if len(s.washer) and not s.is_screw[i]:
            m &= keep_gap(s.washer, .2).all(0)
        fp = s.F[s.refs[i]].GetFPIDAsString()
        sd = "B" if s.side[i] else "F"
        area = lambda l, t, r_, b_, q: np.maximum(0, np.minimum(r_, q[2]) - np.maximum(l, q[0])) * np.maximum(0, np.minimum(b_, q[3]) - np.maximum(t, q[1]))
        for side, q, _, pk in s.keep:
            if sd in side and not (pk and not any(p in fp for p in pk)):
                m &= area(L, T, Rr, B, q) <= area(*oc, q) + 1e-9          # no new intrusion, an old one may only shrink
        if s.areas and m.any():
            from shapely.geometry import LineString, Point, box as sbox
            x0, y0 = s.xy[i]
            pb = s.padbox[s.refs[i]]
            inside = lambda x, y: sum(sbox(x + q[0], y + q[1], x + q[2], y + q[3]).intersection(P).area for q in pb for _, P in s.areas)
            old = inside(x0, y0)
            for k in np.nonzero(m)[0]:
                if inside(X[k], Y[k]) > old + 1e-9:            # copper of a pad may not enter an isolation band further
                    m[k] = False                              # (seen: pad centre outside, pad edge 0.13 mm inside)
                    continue
                for px, py, _ in s.pads[s.refs[i]]:
                    a, b_ = (x0 + px, y0 + py), (X[k] + px, Y[k] + py)
                    if abs(a[0] - b_[0]) + abs(a[1] - b_[1]) < 1e-9:
                        continue
                    if any(P.contains(Point(b_)) and not P.contains(Point(a)) or LineString([a, b_]).crosses(P.exterior) for _, P in s.areas):
                        m[k] = False
                        break
        return m

    def mst(s, n, r=None, X=None, Y=None):
        """Manhattan MST of net n, part r at candidate positions (X, Y) when given. Vectorised Prim."""
        shape = X.shape if X is not None else (1,)
        pts = []
        for o, k in s.net[n]:
            px, py, _ = s.pads[o][k]
            pts.append((X + px, Y + py) if o == r and X is not None else (s.xy[s.ix[o], 0] + px, s.xy[s.ix[o], 1] + py))
        xs = np.stack([np.broadcast_to(p[0], shape).ravel() for p in pts], 1).astype(float)
        ys = np.stack([np.broadcast_to(p[1], shape).ravel() for p in pts], 1).astype(float)
        N, k = xs.shape
        D = np.abs(xs[:, :, None] - xs[:, None, :]) + np.abs(ys[:, :, None] - ys[:, None, :])
        inn = np.zeros((N, k), bool); inn[:, 0] = True
        best, tot, ar = D[:, 0, :].copy(), np.zeros(N), np.arange(N)
        for _ in range(k - 1):
            b2 = np.where(inn, np.inf, best)
            j = np.argmin(b2, 1)
            tot += b2[ar, j]; inn[ar, j] = True
            best = np.minimum(best, D[ar, j, :])
        return tot.reshape(shape) if X is not None else float(tot[0])

    def wire(s, r, X, Y):
        """(sum growth, worst single-net growth) of the nets of r, per candidate."""
        grow, worst = np.zeros(X.shape), np.zeros(X.shape)
        for n in s.nets_of.get(r, ()):
            v = s.mst(n, r, X, Y) - s.mst(n)
            grow += v; worst = np.maximum(worst, v)
        return grow, worst

    def gaps(s, i, X, Y, skip=()):
        c = s.cy[i]
        L, T, Rr, B = X + c[0], Y + c[1], X + c[2], Y + c[3]
        same = [j for j in s.near(i, X, Y) if s.side[j] == s.side[i] and j not in skip]
        if not same:
            return np.full(X.shape, 9.0), np.zeros(X.shape)
        d, _ = boxes_dist(s.absq(same), L, T, Rr, B)
        return d.min(0), (d < s.R["want"] - 1e-6).sum(0)

    def slot_boxes(s, i, x, y):
        f = s.F[s.refs[i]]
        h = SILK["classes"]["small"][0] if f.GetPadCount() <= 2 else SILK["classes"]["ic"][0]
        w = len(s.refs[i]) * h * SILK["aspect"] + .15
        q, g = s.bd[i] + np.array([x, y, x, y]), s.R["label_gap"]
        cx, cy = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
        out = []
        for W, H in ((w, h), (h, w)):
            out += [(cx - W / 2, q[1] - g - H, cx + W / 2, q[1] - g), (cx - W / 2, q[3] + g, cx + W / 2, q[3] + g + H),
                    (q[0] - g - W, cy - H / 2, q[0] - g, cy + H / 2), (q[2] + g, cy - H / 2, q[2] + g + W, cy + H / 2)]
        return np.array(out)

    def free_slots(s, i, x, y, ignore=()):
        """Free label slots of part i at (x, y): not on a body of its side, a washer, another label or the edge band."""
        S = s.slot_boxes(i, x, y)
        e = s.e
        ok = (S[:, 0] > e[0] + .4) & (S[:, 1] > e[1] + .4) & (S[:, 2] < e[2] - .4) & (S[:, 3] < e[3] - .4)
        A = s.bd + np.hstack([s.xy, s.xy])
        lo, hi = S[:, :2].min(0) - 1, S[:, 2:].max(0) + 1
        m = ((s.side == s.side[i]) | s.is_screw) & (A[:, 2] > lo[0]) & (A[:, 0] < hi[0]) & (A[:, 3] > lo[1]) & (A[:, 1] < hi[1])
        lab = (s.lab_back == s.side[i]) & ~np.isnan(s.lab[:, 0])
        m[i] = lab[i] = False
        for j in ignore:
            m[j] = lab[j] = False
        O = np.vstack([A[m], s.lab[lab]])
        if len(O):
            ov = (S[:, None, 0] < O[None, :, 2]) & (S[:, None, 2] > O[None, :, 0]) & (S[:, None, 1] < O[None, :, 3]) & (S[:, None, 3] > O[None, :, 1])
            ok &= ~ov.any(1)
        return S[ok]

    def slot_loss(s, i, X, Y):
        """Per candidate: neighbours that have a free label slot today and would have none."""
        lost = np.zeros(X.shape)
        b = s.bd[i]
        for j in s.near(i, X, Y, 4.0):
            if s.side[j] != s.side[i] or s.is_screw[j]:
                continue
            S = s.free_slots(j, *s.xy[j], ignore=(i,))
            if not len(S):
                continue
            cover = np.ones(X.shape, bool)
            for q in S:
                cover &= (X + b[0] < q[2]) & (X + b[2] > q[0]) & (Y + b[1] < q[3]) & (Y + b[3] > q[1])
            lost += cover
        return lost

    def move(s, i, x, y):
        d = np.array([x, y]) - s.xy[i]
        s.xy[i] = x, y
        if not np.isnan(s.lab[i, 0]):
            s.lab[i] += np.tile(d, 2)        # the label travels with its part until the label engine runs again


def rows_of(B):
    """Rows of three or more equal FLEXIBLE parts on one line: same footprint, angle and side; shared centre line."""
    pool = defaultdict(list)
    for r in sorted(B.mov):
        i = B.ix[r]
        if B.cls[r]["mobility"] == "FLEXIBLE":
            pool[B.F[r].GetFPIDAsString(), round(B.F[r].GetOrientationDegrees()) % 180, bool(B.side[i])].append(i)
    out, used = [], set()
    for idx in pool.values():
        found = []
        for ax in (0, 1):
            line = defaultdict(list)
            for i in idx:
                line[round(B.xy[i, 1 - ax] / .05)].append(i)
            for l in line.values():
                l.sort(key=lambda i: B.xy[i, ax])
                run = [l[0]]
                for i in l[1:] + [None]:
                    if i is not None and B.xy[i, ax] - B.xy[run[-1], ax] <= B.R["row_reach"]:
                        run.append(i)
                    else:
                        if len(run) >= 3:
                            found.append((ax, run))
                        run = [i]
        for ax, run in sorted(found, key=lambda v: -len(v[1])):
            if not used & set(run):
                out.append((ax, run)); used |= set(run)
    return out


def triggers(B, measured=None, dens=None):
    out = defaultdict(list)
    hot = []
    for side, d in (dens or {}).items():
        hot += [(side == "bottom", h) for h in d["hot"] if h["cause"] == "placement"]
    for r in sorted(B.mov):
        i = B.ix[r]
        g = float(B.gaps(i, np.array([B.xy[i, 0]]), np.array([B.xy[i, 1]]))[0][0])
        inhot = [h for bk, h in hot if bk == B.side[i] and abs(B.xy[i, 0] - h["x"]) < h["window"] / 2 and abs(B.xy[i, 1] - h["y"]) < h["window"] / 2]
        if g < B.R["gap_trigger"] - 1e-6:
            out[r].append(f"courtyard gap {g:.2f} mm < {B.R['gap_trigger']} mm")
        elif g < B.R["want"] - 1e-6 and inhot:
            out[r].append(f"courtyard gap {g:.2f} mm in crowded window ({inhot[0]['x']}, {inhot[0]['y']})")
        if not len(B.free_slots(i, *B.xy[i])):
            out[r].append("no free label slot")
    import re
    for k in ("ambiguous", "merged", "close", "touch", "intruder", "unplaced"):
        for t in (measured or {}).get(k, []):
            names = [w for w in re.findall(r"[A-Za-z_]+\d+[A-Za-z]?", t) if w in B.ix]
            for w in names:
                if w in B.mov:
                    comp = [o for o in names if o != w]
                    out[w].append(f"label {k}" + (f" with {comp[0]}" if comp else ""))
    return {r: sorted(set(v)) for r, v in out.items()}


def objective(B, i, X, Y, slack, reach):
    R, W = B.R, B.R["weights"]
    x0, y0 = B.xy[i]
    d = np.hypot(X - x0, Y - y0)
    g, n = B.gaps(i, X, Y)
    grow, worst = B.wire(B.refs[i], X, Y)
    own = np.array([len(B.free_slots(i, x, y)) for x, y in zip(X, Y)])
    lost = B.slot_loss(i, X, Y)
    score = (W["gap"] * np.maximum(0, R["want"] - np.minimum(g, R["want"])) / R["want"] + W["tight"] * n / 4 + W["label"] * ((own == 0) + lost)
             + W["move"] * d / max(reach, 1e-6) + W["link"] * np.maximum(grow, 0) / max(slack, 1e-6))
    return score, dict(d=d, gap=g, tight=n, grow=grow, worst=worst, own=own, lost=lost)


def fixes(m, k, k0, min_fix):
    """The move must remove the reason it was made for."""
    sep = "sep" in m and m["sep"][k] >= m["sep"][k0] + min_fix
    return m["lost"][k] == 0 and (m["gap"][k] >= m["gap"][k0] + min_fix or m["tight"][k] < m["tight"][k0] or (m["own"][k0] == 0 and m["own"][k] > 0) or sep)


def respace(B, ax, run, why, R, count, rnd):
    """One uniform pitch for a row, centred on the old row. Taken only when the worst member gap (to any neighbour) grows by
    min_fix or a member gains a label slot, no member ends below min(its old gap, want), and no neighbour loses its last slot."""
    P = B.xy[run, ax]
    pitch0, mid = (P[-1] - P[0]) / (len(run) - 1), (P[-1] + P[0]) / 2
    one = lambda i: (np.array([B.xy[i, 0]]), np.array([B.xy[i, 1]]))
    def state():
        g = np.array([B.gaps(i, *one(i))[0][0] for i in run])
        z = sum(not len(B.free_slots(i, *B.xy[i])) for i in run)
        return g, z
    near = sorted({j for i in run for j in B.near(i, *one(i), 4.0) if B.side[j] == B.side[i] and j not in run and not B.is_screw[j]})
    slots0 = {j: len(B.free_slots(j, *B.xy[j])) for j in near}
    g0, z0 = state()
    old = B.xy[run].copy()
    best = None
    for pitch in np.arange(pitch0 + R["step"] / 2, pitch0 + 1.01, R["step"] / 2):
        new = mid + (np.arange(len(run)) - (len(run) - 1) / 2) * pitch
        info, ok = [], True
        for j, i in enumerate(run):
            mob = B.cls[B.refs[i]]
            slack = R["slack"][mob["mobility"]] * (1 if mob.get("certain", True) else .5)
            X, Y = (np.array([new[j]]), np.array([B.xy[i, 1]])) if ax == 0 else (np.array([B.xy[i, 0]]), np.array([new[j]]))
            if abs(new[j] - P[j]) > R["reach"][mob["mobility"]] + 1e-6 or not B.legal(i, X, Y, skip=run)[0]:
                ok = False; break
            grow, worst = B.wire(B.refs[i], X, Y)
            if worst[0] > slack + 1e-6 or grow[0] > R["total_slack"] + 1e-6:
                ok = False; break
            info.append((i, float(X[0]), float(Y[0]), float(grow[0])))
        if not ok:
            continue
        for i, x, y, _ in info:
            B.move(i, x, y)
        g1, z1 = state()
        lost = any(slots0[j] and not len(B.free_slots(j, *B.xy[j])) for j in near)
        for i, xy in zip(run, old):
            B.move(i, *xy)
        good = not lost and (g1 >= np.minimum(g0, R["want"]) - 1e-6).all() and (g1.min() >= g0.min() + R["min_fix"] or z1 < z0)
        if good:
            best = pitch, info, g1
            if g1.min() >= R["want"] - 1e-6:
                break
    if not best:
        return []
    pitch, info, g1 = best
    names, out = [B.refs[i] for i in run], []
    for (i, x, y, grow), ga, gb in zip(info, g0, g1):
        r = B.refs[i]
        before = tuple(float(v) for v in np.round(B.xy[i], 3))
        B.move(i, x, y); count[r] += 1
        if np.hypot(x - before[0], y - before[1]) < 1e-6:
            continue
        out.append(dict(ref=r, op="respace row", row=names, role=B.cls[r]["role"], mobility=B.cls[r]["mobility"], certain=B.cls[r].get("certain", True),
                        trigger=why, before=before, after=(round(x, 3), round(y, 3)), side="B" if B.side[i] else "F", rotation="unchanged",
                        distance=round(float(np.hypot(x - before[0], y - before[1])), 3), gap=(round(float(ga), 3), round(float(gb), 3)),
                        row_worst_gap=(round(float(g0.min()), 3), round(float(g1.min()), 3)), pitch=(round(float(pitch0), 3), round(float(pitch), 3)),
                        wire_change_mm=round(grow, 3), round=rnd + 1, checks="courtyard, edge, other-side THT, washers, keepouts, rule areas, per-net slack, neighbour label slots"))
    return out


def refine(b, cls, cfg=None, measured=None, dens=None, verbose=True):
    """Moves parts of board b in place. Returns the move log."""
    require_unrouted(b)
    cfg = cfg or {}
    R = {**RULES, **cfg.get("placement", {})}
    R["weights"] = {**RULES["weights"], **cfg.get("placement", {}).get("weights", {})}
    B = Board(b, cls, R, cfg)
    todo = triggers(B, measured, dens)
    rows = rows_of(B) if R["respace"] else []
    in_row = {i for _, run in rows for i in run}
    log, visits, count = [], defaultdict(set), defaultdict(int)
    for rnd in range(R["rounds"]):
        n = 0
        for ax, run in rows:
            names = [B.refs[i] for i in run]
            why = sorted({t for r in names for t in todo.get(r, [])})
            if why and all(count[r] < R["max_moves"] for r in names):
                moved = respace(B, ax, run, why, R, count, rnd)
                log += moved; n += bool(moved)
        for r in sorted(todo, key=lambda r: (-len(todo[r]), r)):
            i = B.ix[r]
            if i in in_row or count[r] >= R["max_moves"]:
                continue
            c = B.cls[r]
            mob = c["mobility"]
            reach, slack = R["reach"][mob], R["slack"][mob] * (1 if c.get("certain", True) else .5)
            x0, y0 = B.xy[i]
            g = np.arange(-reach, reach + 1e-6, R["step"])
            X, Y = [v.ravel() for v in np.meshgrid(x0 + g, y0 + g)]
            keep = np.hypot(X - x0, Y - y0) <= reach + 1e-6
            X, Y = X[keep], Y[keep]
            here = np.hypot(X - x0, Y - y0) < 1e-9
            m = B.legal(i, X, Y) | here
            X, Y, here = X[m], Y[m], here[m]
            grow, worst = B.wire(r, X, Y)
            m = ((worst <= slack + 1e-6) & (grow <= R["total_slack"] + 1e-6)) | here
            X, Y, here = X[m], Y[m], here[m]
            if len(X) <= 1:
                continue
            score, met = objective(B, i, X, Y, slack, reach)
            k0 = int(np.nonzero(here)[0][0])
            comp = [t.split(" with ")[1] for t in todo[r] if " with " in t]
            if comp:                                      # label conflict with a named part: distance between the two bodies
                Q = np.array([B.bd[B.ix[o]] + np.tile(B.xy[B.ix[o]], 2) for o in comp if o in B.ix])
                b_ = B.bd[i]
                sep, _ = boxes_dist(Q, X + b_[0], Y + b_[1], X + b_[2], Y + b_[3])
                met["sep"] = sep.min(0)
                score = score - B.R["weights"]["label"] * np.minimum(np.maximum(0, met["sep"] - met["sep"][k0]), .5) / .5
            pick = None
            for k in np.lexsort((Y, X, met["d"], np.round(score, 6))):
                if here[k] or score[k] >= score[k0] - R["min_gain"]:
                    break
                if (round(float(X[k]), 3), round(float(Y[k]), 3)) in visits[r] or not fixes(met, k, k0, R["min_fix"]):
                    continue
                pick = k
                break
            if pick is None:
                continue
            k = pick
            visits[r].add((round(float(x0), 3), round(float(y0), 3)))
            B.move(i, float(X[k]), float(Y[k])); count[r] += 1; n += 1
            log.append(dict(ref=r, op="single", role=c["role"], mobility=mob, certain=c.get("certain", True), trigger=todo[r],
                            before=(round(float(x0), 3), round(float(y0), 3)), after=(round(float(X[k]), 3), round(float(Y[k]), 3)), side="B" if B.side[i] else "F",
                            rotation="unchanged", distance=round(float(met["d"][k]), 3), gap=(round(float(met["gap"][k0]), 3), round(float(met["gap"][k]), 3)),
                            tight=(int(met["tight"][k0]), int(met["tight"][k])), label_slots=(int(met["own"][k0]), int(met["own"][k])),
                            wire_change_mm=round(float(met["grow"][k]), 3), score=(round(float(score[k0]), 3), round(float(score[k]), 3)), round=rnd + 1,
                            checks=f"courtyard, edge, other-side THT, washers, keepouts, rule areas, per-net slack {slack:.2f} mm"))
        if verbose:
            print(f"  refine round {rnd + 1}: moved {n}", flush=True)
        if not n:
            break
        todo = triggers(B, None, dens)
    for r in sorted({m["ref"] for m in log}):
        x, y = B.xy[B.ix[r]]
        B.F[r].SetPosition(pcbnew.VECTOR2I(nm(float(x)), nm(float(y))))
    return log


if __name__ == "__main__":
    A = sys.argv
    arg = lambda k: A[A.index(k) + 1] if k in A else None
    cfg = json.load(open(arg("--config"))) if arg("--config") else {}
    b = pcbnew.LoadBoard(A[1])
    cls = classify(b, arg("--netlist"), cfg)
    log = refine(b, cls, cfg)
    print("moved", len({m["ref"] for m in log}))
    for m in log:
        print(f"  {m['ref']:8} {m['op']:11} {m['role']:22} {m['before']} -> {m['after']} {m['distance']} mm  gap {m['gap']}  wire {m['wire_change_mm']:+.2f}  <- {m['trigger']}")
    if arg("--write"):
        pcbnew.SaveBoard(arg("--write"), b, True)
    if arg("--log"):
        json.dump(log, open(arg("--log"), "w"), indent=1)
