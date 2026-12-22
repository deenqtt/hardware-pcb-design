#!/usr/bin/env python3
"""Side balancing: move small, movable SMD parts from the crowded side of a board to the free side.

Why: a board can be crowded on one side while the other side is almost empty (reference board: 56 % against 15 %
courtyard cover). Spacing and labels on the crowded side cannot improve by moving parts 0.5 mm; they improve when parts
leave. Bottom parts already present means no extra assembly process.

Rules (a candidate that breaks one is never taken):
  - only parts of the allowed mobility classes (default FLEXIBLE), SMD only, never LEDs, switches, test points,
    connectors or anything the classifier could not place (unknown = stays)
  - height known from the package (table HEIGHT) and not above `max_height` of the target side; unknown package = stays
  - on the target side: courtyard gap >= `gap` to every part, >= `tht_gap` to through-hole pads, clear of washers,
    edge distance >= `edge`, no keepout of that side (package filter honoured), no new pad copper in isolation bands
  - per-net wire (Manhattan MST) growth <= `slack`; every signal net that now changes side costs one via (`via_cost`)
Order: tightest parts first (neighbours closer than `want`), fewer new vias first; deterministic. Stops at `target`
cover of the crowded side or `max_moves`. Every move is logged with its reason, gaps before/after and new vias.

   python3 rebalance.py board.kicad_pcb [--config cfg.json] [--netlist x.net] [--write out.kicad_pcb]
Config: {"rebalance": {"target": 0.45, "max_height": {"B": 3.0, "F": 25}, "classes": ["FLEXIBLE"]}}
"""
import json, re, sys
import numpy as np
import pcbnew
from silk_refdes import mm, nm, prefix
from classify import classify
from board_diff import require_unrouted
from placement_refine import Board, RULES as PRULES, boxes_dist

RULES = dict(
    target=0.45,             # courtyard share of the crowded side to aim for [H]
    max_moves=120, label_gap=0.6,
    classes=("FLEXIBLE",),
    gap=0.25,                # to every part on the target side: no new crowding there
    want=0.5,                # a neighbour closer than this counts as tight (same as refine)
    tht_gap=1.0, edge=3.0,
    reach=2.0, step=0.25,    # search around the spot right below the part
    slack=1.0, via_cost=0.3,
    max_height={"F": 25.0, "B": 25.0},
)

# Seated height in mm, upper values of common datasheets [H]. A package not listed has an unknown height and stays.
HEIGHT = [
    (r"(^|[:_])(R|C|L|D|LED)_0201", .35), (r"(^|[:_])(R|C|L|D|LED)_0402", .45), (r"(^|[:_])(R|C|L|D|LED)_0603", .6),
    (r"(^|[:_])(R|C|L|D)_0805", .8), (r"(^|[:_])(R|C|L|D)_1206", .9), (r"(^|[:_])R_2512", .8),
    (r"SOD-523", .7), (r"SOD-323", 1.1), (r"SOD-123F", 1.1), (r"SOD-123", 1.35), (r"SOD-923", .45),
    (r"SOT-23", 1.25), (r"SOT-323|SC-70", 1.1), (r"SOT-363|SC-88", 1.1), (r"SOT-523|SC-89", .9),
]
NEVER = re.compile(r"LED|switch|test point|connector|crystal|oscillator|fiducial|hole|logo", re.I)


def height(fpid):
    for pat, h in HEIGHT:
        if re.search(pat, fpid):
            return h
    return None


def rules(cfg):
    R = {**RULES, **(cfg or {}).get("rebalance", {})}
    R["max_height"] = {**RULES["max_height"], **(cfg or {}).get("rebalance", {}).get("max_height", {})}
    return R


def mirror(q):
    """Courtyard / pad box relative to the part origin after a left-right flip about the origin."""
    return np.array([-q[2], q[1], -q[0], q[3]])


class Cover:
    """Courtyard cover per side as a count raster (0.1 mm): overlaps count once, like density.py; parts can be removed."""
    G = .1

    def __init__(s, B):
        s.B, e = B, B.e
        s.x0, s.y0 = e[0], e[1]
        s.n = {sd: np.zeros((int((e[3] - e[1]) / s.G) + 1, int((e[2] - e[0]) / s.G) + 1), np.int16) for sd in (False, True)}
        for i in range(len(B.refs)):
            if not B.is_screw[i]:
                s.add(i, B.side[i], 1)

    def cells(s, q):
        return (slice(max(0, int((q[1] - s.y0) / s.G)), max(0, int(np.ceil((q[3] - s.y0) / s.G)))),
                slice(max(0, int((q[0] - s.x0) / s.G)), max(0, int(np.ceil((q[2] - s.x0) / s.G)))))

    def add(s, i, side, k, q=None):
        q = s.B.absq(i)[0] if q is None else q
        s.n[side][s.cells(q)] += k

    def share(s, side):
        return float((s.n[side] > 0).mean())


def rebalance(b, cls=None, cfg=None, netfile=None, verbose=True):
    """Moves parts of board b in place. Returns the move log."""
    require_unrouted(b)
    cfg = cfg or {}
    R = rules(cfg)
    cls = cls or classify(b, netfile, cfg)
    PR = {**PRULES, **cfg.get("placement", {})}
    PR["weights"] = {**PRULES["weights"], **cfg.get("placement", {}).get("weights", {})}
    B = Board(b, cls, PR, cfg)
    e = B.e
    A = (e[2] - e[0]) * (e[3] - e[1])
    C = Cover(B)
    cov = {s: C.share(s) for s in (False, True)}
    src = max(cov, key=cov.get)
    dst = not src
    log = []
    if cov[src] <= R["target"]:
        b._rebalance = dict(start={("B" if k else "F"): round(v, 3) for k, v in cov.items()}, reached=True, moved=0)
        return log
    planes = {p.GetNetname() for f in b.GetFootprints() for p in f.Pads() if re.match(r"PLANE", p.GetNetClassName() or "")}
    sidename = lambda s: "B" if s else "F"

    def tight(i):
        g = B.gaps(i, np.array([B.xy[i, 0]]), np.array([B.xy[i, 1]]))
        return float(g[0][0]), int(g[1][0]) if len(g) > 1 else 0

    def vias(i):
        r = B.refs[i]
        n = 0
        for net in {nn for _, _, nn in B.pads[r]} - planes - {""}:
            if any(B.side[B.ix[o]] == src and not B.F[o].Pads()[0].HasHole() for o, _ in B.net.get(net, []) if o != r):
                n += 1
        return n

    cand = []
    for i, r in enumerate(B.refs):
        c = cls.get(r, {})
        f = B.F[r]
        h = height(f.GetFPIDAsString())
        if B.side[i] != src or c.get("mobility") not in R["classes"] or NEVER.search(c.get("role", "")) \
                or any(p.HasHole() for p in f.Pads()) or h is None or h > R["max_height"][sidename(dst)] or not len(f.Pads()):
            continue
        g, t = tight(i)
        cand.append((-t, g, vias(i), r, h))
    # potential: cover of the crowded side with every candidate gone (upper bound of what this tool can do)
    for _, _, _, r, _ in cand:
        C.add(B.ix[r], src, -1)
    potential = C.share(src)
    for _, _, _, r, _ in cand:
        C.add(B.ix[r], src, 1)
    cand.sort(key=lambda x: (x[0] + R["via_cost"] * x[2], x[1], x[3]))
    # ink already on the target side: a part landing on or next to a label makes it read as the wrong part
    # (found on the first real run: three labels turned ambiguous, a function row got an intruder)
    silk = pcbnew.B_SilkS if dst else pcbnew.F_SilkS

    def box(t):
        q = t.GetBoundingBox()
        return [mm(q.GetLeft()), mm(q.GetTop()), mm(q.GetRight()), mm(q.GetBottom())]
    ink = [box(f.Reference()) for f in b.GetFootprints() if f.Reference().IsVisible() and f.Reference().GetLayer() == silk]
    ink += [box(t) for t in b.GetDrawings() if isinstance(t, pcbnew.PCB_TEXT) and t.GetLayer() == silk]
    ink += [box(t) for g in b.Groups() for t in g.GetItems() if isinstance(t, pcbnew.PCB_TEXT) and t.GetLayer() == silk and t.GetParentGroup()]
    ink = np.array(ink, float).reshape(-1, 4)
    why = dict(edge=0, gap=0, tht=0, washer=0, labels=0, keepout=0, proximity=0, isolation=0, wire=0)
    # proximity rules (config `proximity`): a flipped part must keep each named pad within its limit (or not farther than
    # it already was). Found on the first real run: a DI input cap went to the bottom, 6.8 mm from its pin (limit 5).
    prox = {}
    for rule in cfg.get("proximity", []):
        (ra, pa), (rb, pb_) = rule["a"].split("."), rule["b"].split(".")
        prox.setdefault(ra, []).append((pa, rb, pb_, rule["max"]))
        prox.setdefault(rb, []).append((pb_, ra, pa, rule["max"]))

    def pxy(ref, num):
        q = B.F[ref].FindPadByNumber(num).GetPosition()
        return mm(q.x), mm(q.y)
    for neg_t, g0, nv, r, h in cand:
        if cov[src] <= R["target"] or len(log) >= R["max_moves"]:
            break
        i = B.ix[r]
        x0, y0 = B.xy[i]
        cy = mirror(B.cy[i])
        fp = B.F[r].GetFPIDAsString()
        steps = np.arange(-R["reach"], R["reach"] + 1e-9, R["step"])
        X, Y = np.meshgrid(x0 + steps, y0 + steps)
        X, Y = X.ravel(), Y.ravel()
        o = np.argsort(np.hypot(X - x0, Y - y0), kind="stable")
        X, Y = X[o], Y[o]
        L, T, Rr, Bm = X + cy[0], Y + cy[1], X + cy[2], Y + cy[3]
        m = (L - e[0] >= R["edge"]) & (T - e[1] >= R["edge"]) & (e[2] - Rr >= R["edge"]) & (e[3] - Bm >= R["edge"])
        stage = ["edge"] if not m.any() else []
        other = [j for j in range(len(B.refs)) if j != i and B.side[j] == dst and not B.is_screw[j]]
        if other:
            d, _ = boxes_dist(B.absq(other), L, T, Rr, Bm)
            ov = (np.minimum(B.absq(other)[:, 2:3], Rr[None]) > np.maximum(B.absq(other)[:, 0:1], L[None])) & (np.minimum(B.absq(other)[:, 3:4], Bm[None]) > np.maximum(B.absq(other)[:, 1:2], T[None]))
            m &= ((d >= R["gap"]) & ~ov).all(0)
            stage += ["gap"] if not m.any() and not stage else []
        if len(B.tht_of):
            Q = B.tht_rel + np.hstack([B.xy[B.tht_of], B.xy[B.tht_of]])
            m &= (boxes_dist(Q, L, T, Rr, Bm)[0] >= R["tht_gap"]).all(0)
            stage += ["tht"] if not m.any() and not stage else []
        if len(B.washer):
            m &= (boxes_dist(B.washer, L, T, Rr, Bm)[0] >= .2).all(0)
            stage += ["washer"] if not m.any() and not stage else []
        if len(ink):
            m &= (boxes_dist(ink, L, T, Rr, Bm)[0] >= R["label_gap"]).all(0)
            stage += ["labels"] if not m.any() and not stage else []
        for side, q, _, pk in B.keep:
            if sidename(dst) in side and not (pk and not any(p in fp for p in pk)):
                m &= ~((L < q[2]) & (Rr > q[0]) & (T < q[3]) & (Bm > q[1]))
        stage += ["keepout"] if not m.any() and not stage else []
        for mine, oref, onum, lim in prox.get(r, []):
            if oref not in B.ix:
                continue
            px, py = pxy(r, mine); ox, oy = pxy(oref, onum)
            dx, dy = px - x0, py - y0                       # pad offset; a left-right flip mirrors x
            now = np.abs(X - dx - ox) + np.abs(Y + dy - oy)
            m &= now <= max(lim, abs(px - ox) + abs(py - oy)) + 1e-6
        stage += ["proximity"] if not m.any() and not stage else []
        pb = [mirror(np.array(q)) for q in B.padbox[r]]
        if B.areas and m.any():
            from shapely.geometry import box as sbox
            inside = lambda x, y, P_: sum(sbox(x + q[0], y + q[1], x + q[2], y + q[3]).intersection(P).area for q in P_ for _, P in B.areas)
            old = inside(x0, y0, [np.array(q) for q in B.padbox[r]])
            for k in np.nonzero(m)[0]:
                if inside(X[k], Y[k], pb) > old + 1e-9:
                    m[k] = False
        if not m.any():
            why[stage[0] if stage else "isolation"] += 1
            continue
        # wire: pads mirror about the origin; per-net growth (Manhattan MST) within slack, sum within 2 x slack
        pads0 = B.pads[r]
        nets = list(B.nets_of.get(r, ()))
        base = {n_: float(np.ravel(B.mst(n_))[0]) for n_ in nets}
        idx = np.nonzero(m)[0]
        B.pads[r] = [(-px, py, nn) for px, py, nn in pads0]
        grow, worst = np.zeros(len(idx)), np.zeros(len(idx))
        for n_ in nets:
            v = np.maximum(0, B.mst(n_, r, X[idx], Y[idx]) - base[n_])
            grow += v; worst = np.maximum(worst, v)
        B.pads[r] = pads0
        ok = np.nonzero((worst <= R["slack"] + 1e-9) & (grow <= 2 * R["slack"] + 1e-9))[0]
        if not len(ok):
            why["wire"] += 1
            continue
        took = (idx[ok[0]], float(grow[ok[0]]))
        k, grow = took
        f = B.F[r]
        C.add(i, src, -1)
        f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        f.SetPosition(pcbnew.VECTOR2I(nm(float(X[k])), nm(float(Y[k]))))
        was = cov[src]
        B.side[i] = dst; B.cy[i] = cy; B.pads[r] = [(-px, py, nn) for px, py, nn in pads0]
        B.padbox[r] = [tuple(q) for q in pb]; B.xy[i] = X[k], Y[k]
        C.add(i, dst, 1)
        cov[src], cov[dst] = C.share(src), C.share(dst)
        g1, t1 = tight(i)
        log.append(dict(ref=r, op="side", role=cls[r]["role"], mobility=cls[r]["mobility"], certain=cls[r].get("certain"),
                        trigger=f"{sidename(src)} side crowded ({was:.3f} > target {R['target']}); {-neg_t} neighbours closer than {PR['want']} mm, gap {g0:.2f} mm",
                        before=[round(float(x0), 3), round(float(y0), 3)], after=[round(float(X[k]), 3), round(float(Y[k]), 3)],
                        side=[sidename(src), sidename(dst)], distance=round(float(np.hypot(X[k] - x0, Y[k] - y0)), 3),
                        height_mm=h, new_vias=nv, wire_change_mm=round(float(grow), 3), gap=[round(g0, 3), round(g1, 3)],
                        checks=f"height <= {R['max_height'][sidename(dst)]} mm, gap >= {R['gap']} mm on {sidename(dst)}, THT {R['tht_gap']} mm, washers, labels {R['label_gap']} mm, proximity rules, edge {R['edge']} mm, keepouts, isolation bands, wire slack"))
    # what is left: board area needed to reach the target with the parts that must stay (uniform growth)
    need = A * cov[src] / R["target"] if cov[src] > R["target"] > 0 else A
    s_ = float(np.sqrt(need / A))
    b._rebalance = dict(side=sidename(src), target=R["target"], candidates=len(cand), moved=len(log), refused=why,
                        new_vias=sum(m["new_vias"] for m in log), cover_after={sidename(src): round(cov[src], 3), sidename(dst): round(cov[dst], 3)},
                        potential_if_all_candidates_moved=round(potential, 3), reached=cov[src] <= R["target"],
                        grow_needed=None if cov[src] <= R["target"] or R["target"] <= 0 else dict(area_mm2=round(need), scale=round(s_, 3),
                        outline_mm=[round((e[2] - e[0]) * s_, 1), round((e[3] - e[1]) * s_, 1)]))
    if verbose:
        print(json.dumps(b._rebalance))
    return log


if __name__ == "__main__":
    A = sys.argv
    arg = lambda k: A[A.index(k) + 1] if k in A else None
    b = pcbnew.LoadBoard(A[1])
    cfg = json.load(open(arg("--config"))) if arg("--config") else {}
    log = rebalance(b, cfg=cfg, netfile=arg("--netlist"))
    for m in log:
        print(m["ref"], m["side"], m["before"], "->", m["after"], m["trigger"])
    if arg("--write"):
        pcbnew.SaveBoard(arg("--write"), b, True)
