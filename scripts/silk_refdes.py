#!/usr/bin/env python3
"""Silkscreen labels: place, measure, report. Works on any KiCad board; nothing depends on a particular reference number.

  silk_refdes.py BOARD                               measure only, exit 1 when a hard check fails
  silk_refdes.py BOARD --write OUT [--config C.json] [--report R.json]
                                                     place labels, save OUT, measure OUT. Parts and copper are never touched.

Rules
  - references are visible unless explicitly located in an assembly drawing; printed labels must belong to their part
  - two codes on one reading line keep a word gap, otherwise they read as one code ("H5C410")
  - rows and columns of equal parts use one label pattern
  - text size follows the class of the part; the floor size is a fallback that is reported, never a silent shrink
  - function labels need a source; a pad label is checked against the net of that pad and refused when it does not match
  - a board that already is as good as the new solution stays unchanged (second run = no moves)

Config (all keys optional): {"rules": {...RULES...}, "functions": [{"set": "J2", "ref": "J2", "pad": "1", "text": "DI0",
  "net": "DI0", "side": "bottom", "h": 1.0, "source": "netlist"}]}. "net" is a regex on the pad net. Without "pad" the label belongs to the part.
A set is all or nothing: a half labelled connector is worse than none."""
import json, math, re, sys
from collections import Counter, defaultdict
import numpy as np
import pcbnew

mm, nm = pcbnew.ToMM, pcbnew.FromMM
RULES = dict(
    floor=[.8, .15],                    # smallest height / stroke the fab profile and the DRC allow
    classes={"small": [.8, .15], "ic": [.9, .15], "test": [.9, .15], "hole": [.9, .15], "connector": [1.1, .17]},
    aspect=.9,                          # glyph width / height
    gap_item=.11, gap_body=.04,         # label to pad, outline, board text / to a body edge
    sep=.18,                            # any two labels
    word=.8,                            # gap on one reading line, in text heights
    reach=3.2, edge=.4, raster=.025, via_cost=.8, pattern=1.6,
    stay=.5,                            # cost of leaving a valid existing position: equal quality keeps the old place
    block=.5, block_gap=10.0,           # parallel rows of equal parts closer than block_gap should share the text angle
    intrude=3.0,                        # a label inside the line of labels of another row reads as a member of that row
    small_cost=4.0,                     # floor-size candidates always exist but pay this; used only to avoid a conflict, always reported
    connector=["J", "P", "CN", "X", "SW", "S", "F"], test=["TP"], ignore=["FID"])
HEAD = ((1.7, 4.0), (2.2, 5.0), (2.7, 6.0), (3.2, 7.0), (4.3, 9.0), (5.3, 10.0), (6.4, 12.5))      # clearance hole -> washer diameter
GROUP = "silk-functions"
LINE_PITCH = 8.0                       # two labels of one row up to this far apart still read as one line


def box(b):
    return mm(b.GetLeft()), mm(b.GetTop()), mm(b.GetRight()), mm(b.GetBottom())


def rgap(a, b):
    return math.hypot(max(a[0] - b[2], b[0] - a[2], 0), max(a[1] - b[3], b[1] - a[3], 0))


def claim(q, b):
    """How strongly a reader links text q to body b, 0 = best: gap, plus how far the text sits outside the span of the body.
    The gap alone is not enough: a text touching the corner of its own part but centred beside another one is read as the other."""
    dx, dy = np.abs((q[0] + q[2] - b[0] - b[2]) / 2), np.abs((q[1] + q[3] - b[1] - b[3]) / 2)
    gap = np.hypot(np.maximum(0, np.maximum(b[0] - q[2], q[0] - b[2])), np.maximum(0, np.maximum(b[1] - q[3], q[1] - b[3])))
    return gap + np.minimum(np.maximum(0, dx - (b[2] - b[0]) / 2), np.maximum(0, dy - (b[3] - b[1]) / 2)) + .1 * np.minimum(dx, dy)


def hit(a, b, e=1e-6):
    return a[0] < b[2] - e and b[0] < a[2] - e and a[1] < b[3] - e and b[1] < a[3] - e


def prefix(r):
    return re.match(r"[A-Za-z_]*", r)[0].split("_")[0].upper()


def silk_layer(back):
    return pcbnew.B_SilkS if back else pcbnew.F_SilkS


def screw(f):
    """Washer diameter when the footprint is a mounting hole or ring terminal, else None. Decided by geometry."""
    d = [(mm(p.GetDrillSize().x), p) for p in f.Pads() if p.HasHole()]
    if not d:
        return None
    big, p = max(d, key=lambda v: v[0])
    c = f.GetPosition()
    if big < 1.6 or len({q.GetNumber() for q in f.Pads()}) > 1 or math.hypot(mm(p.GetPosition().x - c.x), mm(p.GetPosition().y - c.y)) > .1:
        return None
    return min(HEAD, key=lambda h: abs(h[0] - big))[1]


def kind(f, R):
    k = prefix(f.GetReference())
    if screw(f):
        return "hole"
    if k in R["test"]:
        return "test"
    if k in R["connector"]:
        return "connector"
    q = body(f)
    return "small" if f.GetPadCount() <= 2 and (q[2] - q[0]) * (q[3] - q[1]) < 12 else "ic"


def body(f):
    """Area hidden after assembly: fab outline and pads, or the washer of a screw."""
    s = screw(f)
    if s:
        x, y = mm(f.GetPosition().x), mm(f.GetPosition().y)
        return x - s / 2, y - s / 2, x + s / 2, y + s / 2
    fab = pcbnew.B_Fab if f.IsFlipped() else pcbnew.F_Fab
    bs = [box(p.GetBoundingBox()) for p in f.Pads()] + [box(g.GetBoundingBox()) for g in f.GraphicalItems() if g.GetLayer() == fab and isinstance(g, pcbnew.PCB_SHAPE)]
    if not bs:
        bs = [box(f.GetBoundingBox(False))]
    return min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)


def outline(g):
    q = box(g.GetBoundingBox())
    if isinstance(g, pcbnew.PCB_SHAPE) and g.GetShape() == pcbnew.SHAPE_T_SEGMENT:
        a, c, w = g.GetStart(), g.GetEnd(), mm(g.GetWidth()) / 2
        n = max(1, int(min(abs(a.x - c.x), abs(a.y - c.y)) / nm(.1)))
        for i in range(n):
            p, s = [(mm(a.x) + (mm(c.x) - mm(a.x)) * k / n, mm(a.y) + (mm(c.y) - mm(a.y)) * k / n) for k in (i, i + 1)]
            yield min(p[0], s[0]) - w, min(p[1], s[1]) - w, max(p[0], s[0]) + w, max(p[1], s[1]) + w
    elif isinstance(g, pcbnew.PCB_SHAPE) and g.GetShape() == pcbnew.SHAPE_T_RECT and not g.IsSolidFill():
        w = .1
        yield q[0], q[1], q[2], q[1] + w
        yield q[0], q[3] - w, q[2], q[3]
        yield q[0], q[1], q[0] + w, q[3]
        yield q[2] - w, q[1], q[2], q[3]
    else:
        yield q


def function_texts(b):
    return [t for g in b.Groups() if g.GetName() == GROUP for t in g.GetItems()]


def obstacles(b, back, R):
    """(box, description, class) that a label on this side must not touch."""
    own = {t.m_Uuid.AsString() for t in function_texts(b)}
    out = []
    for f in b.GetFootprints():
        r = f.GetReference()
        if f.IsFlipped() == back or screw(f):
            out.append((body(f), "part " + r, "body"))
        for p in f.Pads():
            if p.HasHole() or f.IsFlipped() == back:
                q = box(p.GetBoundingBox())
                try:
                    k = max(0.0, mm(p.GetSolderMaskExpansion(pcbnew.B_Mask if back else pcbnew.F_Mask)))     # mask opening, not only copper
                except Exception:
                    k = 0.0
                out.append(((q[0] - k, q[1] - k, q[2] + k, q[3] + k), f"pad {r}.{p.GetNumber()}", "item"))
        for g in f.GraphicalItems():
            if g.GetLayer() == silk_layer(back):
                out += [(q, "outline " + r, "item") for q in outline(g)]
    for d in b.GetDrawings():
        if d.GetLayer() == silk_layer(back) and d.m_Uuid.AsString() not in own:
            out.append((box(d.GetBoundingBox()), "board text", "item"))
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            out.append((box(t.GetBoundingBox()), "via", "via"))
    return out


def style(t, back, h, stroke, R):
    t.SetVisible(True)
    t.SetLayer(silk_layer(back))
    t.SetTextSize(pcbnew.VECTOR2I(nm(h * R["aspect"]), nm(h)))
    t.SetTextThickness(nm(stroke))
    if hasattr(t, "SetKeepUpright"):
        t.SetKeepUpright(False)
    t.SetMirrored(back)
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
    t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)


def glyphs(t, grow=0):
    s = pcbnew.SHAPE_POLY_SET()
    t.TransformTextToPolySet(s, nm(grow), nm(.01), pcbnew.ERROR_INSIDE)
    return s


def ink(t):
    return box(glyphs(t).BBox())


def vertical(back):
    return 270 if back else 90          # both read bottom to top when you look at that side


def reads_wrong(t, back):
    return round(t.GetTextAngleDegrees()) % 360 not in (0, vertical(back))


def load_functions(b, cfg):
    """Function labels whose source is stated and whose net fits the pad. The rest is reported, never printed."""
    F = {f.GetReference(): f for f in b.GetFootprints()}
    good, refused = [], []
    for e in cfg.get("functions", []):
        name = f"{e.get('ref')}{'.' + e['pad'] if e.get('pad') else ''} '{e.get('text')}'"
        f = F.get(e.get("ref"))
        why = None
        if not e.get("source"):
            why = "no source"
        elif not f:
            why = "part not on the board"
        elif e.get("pad"):
            p = [p for p in f.Pads() if p.GetNumber() == e["pad"]]
            if not p:
                why = "pad not in the footprint"
            elif not e.get("net"):
                why = "no net given for the pad"
            elif not re.search(e["net"], p[0].GetNetname()):
                why = f"net is {p[0].GetNetname()}"
        if why:
            refused.append((e.get("set", e.get("ref")), name, why))
        else:
            good.append(e)
    dead = {s for s, _, _ in refused}
    refused += [(e.get("set", e["ref"]), f"{e['ref']} '{e['text']}'", "set incomplete") for e in good if e.get("set", e["ref"]) in dead]
    return [e for e in good if e.get("set", e["ref"]) not in dead], refused


class Item:
    pass


def rows(items):
    """Groups of 3 or more equal parts on one line. Found from footprint, angle and position only."""
    pool, out = defaultdict(list), []
    for i, a in enumerate(items):
        if a.fn:
            pool["fn", a.group].append(i)
        else:
            pool[a.fp, a.rot % 180, a.h].append(i)
    for key, idx in pool.items():
        if key[0] == "fn":
            out.append(idx)
            continue
        found = []
        for ax in (0, 1):
            line = defaultdict(list)
            for i in idx:
                line[round(items[i].c[1 - ax] / .1)].append(i)
            for l in line.values():
                l.sort(key=lambda i: items[i].c[ax])
                run = [l[0]]
                for i in l[1:] + [None]:
                    if i is not None and items[i].c[ax] - items[run[-1]].c[ax] <= 12:
                        run.append(i)
                    else:
                        if len(run) >= 3:
                            found.append(run)
                        run = [i]
        used = set()
        for run in sorted(found, key=len, reverse=True):
            run = [i for i in run if i not in used]
            if len(run) >= 3:
                out.append(run)
                used |= set(run)
    return out


class Side:
    """All labels of one board side."""

    def __init__(s, b, back, R, functions, old=None, omitted=()):
        s.b, s.back, s.R = b, back, R
        old = old or {}
        G = s.G = R["raster"]
        e = box(b.GetBoardEdgesBoundingBox())
        s.X0, s.Y0 = e[0] - 1, e[1] - 1
        s.NX, s.NY = int((e[2] - e[0] + 2) / G), int((e[3] - e[1] + 2) / G)
        occ, via = np.zeros((s.NY, s.NX), np.int32), np.zeros((s.NY, s.NX), np.int32)
        def fill(m, q, g):
            m[max(0, math.floor((q[1] - g - s.Y0) / G)):max(0, math.ceil((q[3] + g - s.Y0) / G)), max(0, math.floor((q[0] - g - s.X0) / G)):max(0, math.ceil((q[2] + g - s.X0) / G))] = 1
        for q, _, c in obstacles(b, back, R):
            fill(via if c == "via" else occ, q, R["gap_body"] if c == "body" else R["gap_item"])
        k = R["edge"]
        for q in ((0, 0, e[0] + k, 9999), (0, 0, 9999, e[1] + k), (e[2] - k, 0, 9999, 9999), (0, e[3] - k, 9999, 9999)):
            fill(occ, q, 0)
        s.S, s.V = [np.pad(m.cumsum(0).cumsum(1), ((1, 0), (1, 0))) for m in (occ, via)]
        s.items = []
        s.bodies = []
        for f in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
            if prefix(f.GetReference()) in R["ignore"]:
                continue
            if f.IsFlipped() != back:
                if screw(f):
                    s.bodies.append((None, body(f)))
                continue
            a = Item()
            a.name, a.text, a.fn, a.group = f.GetReference(), f.Reference(), None, None
            a.fp, a.rot, a.c = f.GetFPIDAsString(), round(f.GetOrientationDegrees()), (mm(f.GetPosition().x), mm(f.GetPosition().y))
            a.kind = kind(f, R)
            a.body = body(f)
            a.h, a.stroke = R["classes"][a.kind]
            q = [a.body] + [o for g in f.GraphicalItems() if g.GetLayer() == silk_layer(back) for o in outline(g)]
            a.clear = min(v[0] for v in q), min(v[1] for v in q), max(v[2] for v in q), max(v[3] for v in q)
            a.owner = a.name
            a.prev = old.get(a.name)
            s.bodies.append((a.name, a.body))
            if a.name not in omitted:
                s.items.append(a)
        F = {f.GetReference(): f for f in b.GetFootprints()}
        for e_ in functions:
            f = F[e_["ref"]]
            if (e_.get("side", "bottom" if f.IsFlipped() else "top") == "bottom") != back:
                continue
            a = Item()
            t = pcbnew.PCB_TEXT(b)
            t.SetText(e_["text"])
            a.name, a.text, a.fn, a.group, a.fp, a.rot = f"{e_['ref']}{'.' + e_['pad'] if e_.get('pad') else ''}:{e_['text']}", t, e_, e_.get("set", e_["ref"]), "", 0
            a.kind = "function"
            a.h = max(R["floor"][0], e_.get("h", R["classes"]["ic"][0]))
            a.stroke = max(R["floor"][1], e_.get("stroke", round(a.h * .15, 2)))
            pads = [box(p.GetBoundingBox()) for p in f.Pads() if p.GetNumber() == e_["pad"]] if e_.get("pad") else [body(f)]
            a.body = a.clear = pads[0]
            a.c = (a.body[0] + a.body[2]) / 2, (a.body[1] + a.body[3]) / 2
            a.owner = e_["ref"]
            near = [v for k, v in old.items() if isinstance(k, tuple) and k[1] == e_["text"] and k[2] == back and rgap(v["ink"], a.body) < R["reach"] + .1]
            a.prev = min(near, key=lambda v: rgap(v["ink"], a.body)) if near else None
            s.items.append(a)
        s.B = np.array([q for _, q in s.bodies]).reshape(-1, 4)
        s.Bn = np.array([n or "" for n, _ in s.bodies])
        s.groups = rows(s.items)
        s.gof = {i: g for g, m in enumerate(s.groups) for i in m}
        s.blocks = blocks(s.items, s.groups, R["block_gap"])
        for i, a in enumerate(s.items):
            s.candidates(a)
        for m in s.groups:              # no shared pattern at the preferred size: the whole row takes the floor size, never single members
            I = [s.items[i] for i in m]
            def best():
                k = [{int(v[8]) for v in a.cand if v[8] > 0 and v[4] < 3} for a in I]
                return max((sum(p in v for v in k) for p in set().union(*k)), default=0)
            mixed = len({a.small for a in I}) > 1
            if not I[0].fn and I[0].h > R["floor"][0] and ((n := best()) < len(m) or mixed):
                keep = [(a.cand, a.stroke_used, a.small) for a in I]
                for a in I:
                    s.candidates(a, True)
                if best() < n + 2 and not mixed:
                    for a, k in zip(I, keep):
                        a.cand, a.stroke_used, a.small = k

    def table(s, m, x, y, w, h, up=True):
        G = s.G
        x0 = np.floor((x - s.X0) / G + 1e-6).astype(int); y0 = np.floor((y - s.Y0) / G + 1e-6).astype(int)
        x1 = np.ceil((x + w - s.X0) / G - 1e-6).astype(int); y1 = np.ceil((y + h - s.Y0) / G - 1e-6).astype(int)
        ok = (x0 >= 0) & (y0 >= 0) & (x1 <= s.NX) & (y1 <= s.NY)
        x0, x1 = [np.clip(v, 0, s.NX) for v in (x0, x1)]; y0, y1 = [np.clip(v, 0, s.NY) for v in (y0, y1)]
        return np.where(ok, m[y1, x1] - m[y0, x1] - m[y1, x0] + m[y0, x0], 9999)

    def base(s, a, x, y, w, h, ang):
        """Cost of label positions on their own: distance, ownership, centring, vertical text, vias."""
        q, R = a.body, s.R
        t = (x, y, x + w, y + h)
        own = np.hypot(np.maximum(0, np.maximum(q[0] - t[2], x - q[2])), np.maximum(0, np.maximum(q[1] - t[3], y - q[3])))
        mine, near = claim(t, q), np.full(np.shape(x), 9.0)
        for n, o in zip(s.Bn, s.B):
            if n != a.owner and o[0] < q[2] + 9 and o[2] > q[0] - 9 and o[1] < q[3] + 9 and o[3] > q[1] - 9:
                near = np.minimum(near, claim(t, o))
        off = np.minimum(abs(x + w / 2 - (q[0] + q[2]) / 2), abs(y + h / 2 - (q[1] + q[3]) / 2))
        c = abs(own - .15) + .35 * off + 4 * np.maximum(0, mine - near + .1) + 9 * (mine > near) + .15 * (ang != 0)
        return c + R["via_cost"] * (s.table(s.V, x, y, w, h) > 0), own, near

    def candidates(s, a, floor=False):
        R, G, q = s.R, s.G, a.clear
        sizes = [(a.h, a.stroke)] + ([tuple(R["floor"])] if a.h > R["floor"][0] and not a.fn else [])
        sizes = sizes[-1:] if floor else sizes
        alls = []
        for h, stroke in sizes:
            style(a.text, s.back, h, stroke, R)
            out = []
            for ang in (0, vertical(s.back)):
                a.text.SetTextAngleDegrees(ang)
                a.text.SetPosition(pcbnew.VECTOR2I(0, 0))
                k = ink(a.text)
                w, t = k[2] - k[0], k[3] - k[1]
                cx, cy = (a.body[0] + a.body[2] - w) / 2, (a.body[1] + a.body[3] - t) / 2
                P = []                                  # pattern slots: side, distance step, exact and centred
                for n, g in enumerate((.05, .12, .2, .3, .45, .7, 1.0)):
                    P += [(cx, q[1] - g - t, 1 + n), (cx, q[3] + g, 11 + n), (q[0] - g - w, cy, 21 + n), (q[2] + g, cy, 31 + n)]
                gx = np.arange(q[0] - R["reach"] - w, q[2] + R["reach"], 2 * G); gy = np.arange(q[1] - R["reach"] - t, q[3] + R["reach"], 2 * G)
                X, Y = np.meshgrid(gx, gy)
                x = np.concatenate([[p[0] for p in P], X.ravel()]); y = np.concatenate([[p[1] for p in P], Y.ravel()])
                slot = np.concatenate([[p[2] + (100 if ang else 0) for p in P], np.zeros(X.size, int)])
                m = s.table(s.S, x, y, w, t) == 0
                x, y, slot = x[m], y[m], slot[m]
                if not len(x):
                    continue
                c, own, near = s.base(a, x, y, w, t, ang)
                m = own <= R["reach"]
                out.append(np.stack([x, y, x + w, y + t, c, np.full(x.shape, ang), np.full(x.shape, k[0]), np.full(x.shape, k[1]), slot, np.full(x.shape, h)], 1)[m])
            r = np.concatenate(out) if out else np.zeros((0, 10))
            r = s.with_old(a, r, h)
            if h < a.h - 1e-6 and not floor:            # fallback size: costs more, own pattern slots
                r[:, 4] += R["small_cost"]
                r[r[:, 8] > 0, 8] += 1000
            r = r[np.lexsort((r[:, 1], r[:, 0], r[:, 8] == 0, np.round(r[:, 4], 3)))]
            alls.append(np.concatenate([r[r[:, 8] > 0], r[r[:, 8] == 0][:1800]]))
        keep = np.concatenate(alls) if alls else np.zeros((0, 10))
        free = keep[keep[:, 8] == 0]
        keep = np.concatenate([keep[keep[:, 8] > 0], free[np.argsort(free[:, 4], kind="stable")][:2000]])     # bounded work per label
        a.cand = keep
        a.stroke_used, a.small = stroke, floor or not len(alls) or not (alls[0][:, 9] >= a.h - 1e-6).any()

    def with_old(s, a, r, h):
        """Add the existing label position as a candidate; every other candidate pays the stay cost."""
        p = getattr(a, "prev", None)
        if not p or abs(p["h"] - h) > 1e-3 or p["ang"] not in (0, vertical(s.back)):
            return r
        q = p["ink"]
        same = (np.abs(r[:, 0] - q[0]) < .03) & (np.abs(r[:, 1] - q[1]) < .03) & (r[:, 5] == p["ang"])
        if not same.any():
            if s.table(s.S, np.array([q[0] + 2e-3]), np.array([q[1] + 2e-3]), q[2] - q[0] - 4e-3, q[3] - q[1] - 4e-3)[0] > 0:
                return r                                    # old place is on an obstacle: no bonus for it
            c, own, near = s.base(a, np.array([q[0]]), np.array([q[1]]), q[2] - q[0], q[3] - q[1], p["ang"])
            if own[0] > s.R["reach"]:
                return r
            row = np.array([[*q, c[0], p["ang"], q[0] - mm(p["pos"][0]), q[1] - mm(p["pos"][1]), 0, h]])
            r = np.concatenate([r, row])
            same = np.concatenate([same, [True]])
        r = r.copy()
        r[same, :4] = q                                     # a candidate within 0.03 mm of the old place IS the old place:
        r[same, 6], r[same, 7] = q[0] - mm(p["pos"][0]), q[1] - mm(p["pos"][1])   # written back exactly, no drift
        r[~same, 4] += s.R["stay"]
        return r

    def intrude(s, i, r, at, N):
        """Penalty per candidate: label between two aligned labels of a line of equal parts it does not belong to."""
        out = np.zeros(len(r))
        if not hasattr(s, "lp"):
            s.lp = {}
        if i not in s.lp:
            s.lp[i] = line_pairs(s.items, i, N[i])
        P = [(j, k) for j, k in s.lp[i] if j in at and k in at]
        if not P:
            return out
        A, Bm = np.array([at[j] for j, _ in P]), np.array([at[k] for _, k in P])
        return s.R["intrude"] * between_all(r[:, :4], r[:, 5], r[:, 9], A, Bm).any(1)

    def clash_all(s, r, O):
        """Candidate rows r (M) against placed rows O (n): (M, n) with 2 = too close, 1 = reads as one string, 0 = fine."""
        R = s.R
        gx = np.maximum(r[:, None, 0] - O[None, :, 2], O[None, :, 0] - r[:, None, 2]); gy = np.maximum(r[:, None, 1] - O[None, :, 3], O[None, :, 1] - r[:, None, 3])
        hard = (gx < R["sep"]) & (gy < R["sep"])
        word = R["word"] * np.minimum(r[:, None, 9], O[None, :, 9])
        same = (r[:, None, 5] == 0) == (O[None, :, 5] == 0)
        flat = O[None, :, 5] == 0
        h = O[None, :, 9]
        merged = same & np.where(flat, (gx < word) & (gy < -.35 * h), (gy < word) & (gx < -.35 * h))
        return np.where(hard, 2, np.where(merged, 1, 0))

    def clash_map(s, r, at, near):
        """{j: clash codes of all candidates r against the placed label of j} in one matrix operation."""
        J = [j for j in near if j in at]
        if not J:
            return {}
        k = s.clash_all(r, np.array([at[j] for j in J]))
        return {j: k[:, n] for n, j in enumerate(J)}

    def clash(s, r, o):
        """Per candidate row r against one placed row o: 2 = too close, 1 = reads as one string, 0 = fine."""
        return s.clash_all(r, o[None])[:, 0]

    def near(s, i):
        a, r = s.items[i], s.R["reach"] + 5
        return [j for j, c in enumerate(s.items) if j != i and c.body[0] - r < a.body[2] + r and c.body[2] + r > a.body[0] - r and c.body[1] - r < a.body[3] + r and c.body[3] + r > a.body[1] - r]

    def solve(s):
        R, I = s.R, s.items
        N = [s.near(i) for i in range(len(I))]
        at = {}
        # 1. one pattern per row, rows see each other
        pat = {}
        for sweep in range(6):
            moved = False
            for g, m in enumerate(s.groups):
                best = None
                for p in sorted({int(v) for i in m for v in I[i].cand[I[i].cand[:, 8] > 0][:, 8]}):
                    pos, c = {}, 0
                    c += R["block"] * len(m) * sum((pat[h] >= 100) != (p >= 100) for h in s.blocks.get(g, ()) if h in pat) / max(1, len(s.blocks.get(g, ())))
                    for i in m:
                        r = I[i].cand[I[i].cand[:, 8] == p]
                        if not len(r):
                            c += 4
                            continue
                        r = r[:1]
                        c += r[0, 4] + sum({2: 4, 1: 2.5, 0: 0}[int(s.clash(r, o)[0])] for j in N[i] for o in [pos.get(j) if s.gof.get(j) == g else at.get(j)] if o is not None)
                        pos[i] = r[0]
                    if best is None or c < best[0] - 1e-6:
                        best = c, p, pos
                if best:
                    moved |= pat.get(g) != best[1]
                    pat[g] = best[1]
                    for i in m:
                        at.pop(i, None)
                    at.update(best[2])
            if not moved:
                break
        cost = []
        for i, a in enumerate(I):
            c = a.cand[:, 4].copy()
            if i in s.gof and s.gof[i] in pat:
                c += R["pattern"] * (a.cand[:, 8] != pat[s.gof[i]])
            cost.append(c)
        # 2. everything else, conflicting labels are lifted and placed again
        at = {i: r for i, r in at.items() if not any(s.clash(r[None], at[j])[0] for j in N[i] if j in at and j < i)}
        hist = np.zeros(len(I))
        idx = {}
        todo = sorted([i for i in range(len(I)) if i not in at and len(I[i].cand)], key=lambda i: (bool(I[i].fn), len(I[i].cand), I[i].name))
        for _ in range(9000):
            if not todo:
                break
            i = todo.pop(0)
            r, c = I[i].cand, cost[i].copy()
            K = s.clash_map(r, at, N[i])
            for j, k in K.items():
                c += np.where(k == 2, 3 + hist[j] + 6 * bool(I[i].fn), np.where(k == 1, 2.5, 0))
            k = int(np.argmin(c))
            for j, v in K.items():
                if v[k] == 2:
                    del at[j]
                    todo.append(j)
                    hist[j] += .7
            at[i] = r[k]
        s.unplaced = [I[i].name for i in range(len(I)) if i not in at]
        # 3. local improvement, also for pairs that read as one string
        def local(i, r=None, state=None):
            state = state or at
            r = state[i] if r is None else r
            a = I[i]
            c = r[4] + (R["pattern"] if i in s.gof and s.gof[i] in pat and r[8] != pat[s.gof[i]] else 0)
            c += s.intrude(i, r[None], state, N)[0]
            O = [state[j] for j in N[i] if j in state]
            if not O:
                return c
            k = s.clash_all(r[None], np.array(O))[0]
            return c + 50 * (k == 2).sum() + 4 * (k == 1).sum()
        for sweep in range(8):
            gain = 0
            for i in sorted(at, key=lambda i: -local(i)):
                old = local(i)
                if old < .4:
                    break
                r = I[i].cand
                K = s.clash_map(r, at, N[i])
                c = cost[i] + sum((np.where(k == 2, 50, np.where(k == 1, 4, 0)) for k in K.values()), 0) + s.intrude(i, r, at, N)
                k = int(np.argmin(c))
                if c[k] < old - .05:
                    at[i] = r[k]; gain += old - c[k]
                    continue
                if old < 2:
                    continue
                for k in np.argsort(cost[i], kind="stable")[:160:4]:        # move this one, let up to two neighbours give way
                    bad = [j for j, v in K.items() if v[k]]
                    if not 0 < len(bad) <= 2 or cost[i][k] > old:
                        continue
                    st = dict(at); st[i] = r[k]
                    before = old + sum(local(j) for j in bad)
                    for j in bad:
                        cj = cost[j] + sum((np.where(v == 2, 50, np.where(v == 1, 4, 0)) for v in s.clash_map(I[j].cand, st, N[j]).values()), 0)
                        st[j] = I[j].cand[int(np.argmin(cj))]
                    after = sum(local(j, None, st) for j in [i] + bad)
                    if after < before - .1:
                        gain += before - after
                        at.clear(); at.update(st)
                        break
            if gain < .1:
                break
        s.at, s.pat = at, pat
        # function sets are all or nothing
        s.dropped = []
        for g in sorted({a.group for a in I if a.fn}):
            m = [i for i, a in enumerate(I) if a.fn and a.group == g]
            bad = [I[i].name for i in m if i not in at or any(s.clash(at[i][None], at[j])[0] == 2 for j in N[i] if j in at) or at[i][4] >= 9]
            if bad:
                s.dropped.append((g, bad))
                for i in m:
                    at.pop(i, None)

    def current(s):
        """Labels as they are on the board now, in the same form as a candidate; None when a label is missing."""
        out = {}
        for i, a in enumerate(s.items):
            t = a.old
            if not t:
                return None
            q, ang = t["ink"], t["ang"]
            if ang not in (0, vertical(s.back)) or s.table(s.S, np.array([q[0] + 2e-3]), np.array([q[1] + 2e-3]), q[2] - q[0] - 4e-3, q[3] - q[1] - 4e-3)[0] > 0:
                return None
            c = s.base(a, np.array([q[0]]), np.array([q[1]]), q[2] - q[0], q[3] - q[1], ang)[0][0]
            out[i] = np.array([*q, c, ang, 0, 0, 0, t["h"]])
        return out

    def score(s, at):
        """Board level cost without solver state, so an old and a new board are comparable."""
        N = [s.near(i) for i in range(len(s.items))]
        c = sum(r[4] for r in at.values()) + sum(5 for i, a in enumerate(s.items) if i in at and at[i][9] < a.h - 1e-3)
        c += sum({2: 50, 1: 4, 0: 0}[int(s.clash(at[i][None], at[j])[0])] for i in at for j in N[i] if j in at and j < i)
        c += sum(s.intrude(i, at[i][None], at, N)[0] for i in at)
        for m in s.groups:
            c += s.R["pattern"] * off_pattern([(s.items[i].body, at[i][:4], at[i][5]) for i in m if i in at])[0]
        return float(c)


def between_all(q, ang, h, A, B):
    """(M, P): label box q[m] sits in the line of labels A[p] and B[p], between them, at one row pitch or less.
    In line = its projection overlaps both of them by half the smaller extent: a reader then sees one column or row."""
    same = (ang[:, None] == A[None, :, 5]) & (ang[:, None] == B[None, :, 5])
    def ov(lo, hi, u, v):
        return np.maximum(0, np.minimum(hi, v) - np.maximum(lo, u)) / np.maximum(1e-6, np.minimum(hi - lo, v - u))
    x0, x2, y0, y2 = q[:, None, 0], q[:, None, 2], q[:, None, 1], q[:, None, 3]
    cx, cy = (x0 + x2) / 2, (y0 + y2) / 2
    ax, ay = (A[None, :, 0] + A[None, :, 2]) / 2, (A[None, :, 1] + A[None, :, 3]) / 2
    bx, by = (B[None, :, 0] + B[None, :, 2]) / 2, (B[None, :, 1] + B[None, :, 3]) / 2
    col = (ov(x0, x2, A[None, :, 0], A[None, :, 2]) >= .5) & (ov(x0, x2, B[None, :, 0], B[None, :, 2]) >= .5) & ((cy - ay) * (cy - by) < 0) & (np.abs(ay - by) < LINE_PITCH)
    row = (ov(y0, y2, A[None, :, 1], A[None, :, 3]) >= .5) & (ov(y0, y2, B[None, :, 1], B[None, :, 3]) >= .5) & ((cx - ax) * (cx - bx) < 0) & (np.abs(ax - bx) < LINE_PITCH)
    return same & (col | row)


def between(q, ang, h, a, b):
    """1 where a label box q (N x 4) sits in the line of labels a and b (see between_all)."""
    return between_all(q, ang, h, a[None], b[None])[:, 0].astype(float)


def line_pairs(I, i, near):
    """Neighbouring pairs (j, k) of equal parts on one line near part i, i not being one of that line. Their labels form a line.
    Only direct neighbours on the line: O(n) pairs, not O(n^2)."""
    a, out = I[i], []
    lines = defaultdict(list)
    for j in near:
        p = I[j]
        if p.fn or not p.fp:
            continue
        lines[p.fp, p.rot % 180, "y", round(p.c[1] / .1)].append((p.c[0], j))
        lines[p.fp, p.rot % 180, "x", round(p.c[0] / .1)].append((p.c[1], j))
    for (fp, rot, ax, v), L in lines.items():
        if len(L) < 2:
            continue
        if not a.fn and a.fp == fp and a.rot % 180 == rot and round((a.c[1] if ax == "y" else a.c[0]) / .1) == v:
            continue                                         # i is a member of that line
        L.sort()
        out += [(j, k) for (u, j), (w, k) in zip(L, L[1:]) if w - u <= LINE_PITCH]
    return out


def blocks(items, groups, gap):
    """Rows of equal parts that run parallel and close together. They read as one block."""
    info = []
    for m in groups:
        a = items[m[0]]
        if a.fn:
            info.append(None); continue
        xs, ys = [items[i].c[0] for i in m], [items[i].c[1] for i in m]
        ax = 0 if max(xs) - min(xs) >= max(ys) - min(ys) else 1
        info.append((a.fp, a.rot % 180, a.h, ax, (min(xs), max(xs)) if ax == 0 else (min(ys), max(ys)), np.mean(ys) if ax == 0 else np.mean(xs)))
    out = defaultdict(list)
    for g, p in enumerate(info):
        for h, q in enumerate(info):
            if g != h and p and q and p[:4] == q[:4] and abs(p[5] - q[5]) <= gap and min(p[4][1], q[4][1]) > max(p[4][0], q[4][0]):
                out[g].append(h)
    return dict(out)


def where(body_, q, ang):
    """Side of the part on which the label sits, with its angle and offset. Equal parts in a row should share it."""
    dx, dy = (q[0] + q[2] - body_[0] - body_[2]) / 2, (q[1] + q[3] - body_[1] - body_[3]) / 2
    w, h = (body_[2] - body_[0] + q[2] - q[0]) / 2, (body_[3] - body_[1] + q[3] - q[1]) / 2
    side = ("R" if dx > 0 else "L") if abs(dx) / w > abs(dy) / h else ("B" if dy > 0 else "T")
    return side, bool(ang), round((dx if side in "TB" else dy) / .5)


def off_pattern(rows_):
    k = [where(*r) for r in rows_]
    return (len(k) - Counter(k).most_common(1)[0][1], k) if k else (0, k)


def rules(cfg):
    R = {**RULES, **cfg.get("rules", {})}
    R["classes"] = {**RULES["classes"], **cfg.get("rules", {}).get("classes", {})}
    R["classes"] = {k: [max(h, R["floor"][0]), max(stroke, R["floor"][1])]
                    for k, (h, stroke) in R["classes"].items()}
    return R


def assembly_locations(b, cfg):
    policy = cfg.get("silkscreen", {})
    drawing = policy.get("assembly_drawing", "")
    omitted = policy.get("omit_refdes", {})
    if not isinstance(omitted, dict) or any(not isinstance(location, str) or not location.strip()
                                          for location in omitted.values()):
        raise ValueError("silkscreen.omit_refdes must map each reference to a location in the assembly drawing")
    if omitted and (not isinstance(drawing, str) or not drawing.strip()):
        raise ValueError("silkscreen.assembly_drawing is required to omit references")
    unknown = sorted(omitted.keys() - {f.GetReference() for f in b.GetFootprints()})
    if unknown:
        raise ValueError(f"silkscreen.omit_refdes contains unknown references: {', '.join(unknown)}")
    return drawing, omitted


def label(b, cfg=None, verbose=True):
    """Place all labels on board b. Returns a report dict."""
    cfg = cfg or {}
    R = rules(cfg)
    fun, refused = load_functions(b, cfg)
    _, omitted = assembly_locations(b, cfg)
    old = {}
    hidden = 0
    for f in b.GetFootprints():
        t = f.Reference()
        if f.GetReference() in omitted and t.IsVisible() and t.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            t.SetVisible(False)
            hidden += 1
        if t.IsVisible() and t.GetLayer() == silk_layer(f.IsFlipped()):
            old[f.GetReference()] = dict(ink=ink(t), ang=round(t.GetTextAngleDegrees()) % 360, h=mm(t.GetTextHeight()), pos=(t.GetPosition().x, t.GetPosition().y), w=t.GetTextSize().x, s=t.GetTextThickness())
    for t in function_texts(b):
        old["fn", t.GetText(), t.GetLayer() == pcbnew.B_SilkS, round(mm(t.GetPosition().x)), round(mm(t.GetPosition().y))] = dict(ink=ink(t), ang=round(t.GetTextAngleDegrees()) % 360, h=mm(t.GetTextHeight()), pos=(t.GetPosition().x, t.GetPosition().y), w=t.GetTextSize().x, s=t.GetTextThickness())
    sides = [Side(b, back, R, fun, old, omitted) for back in (False, True)]
    for g in list(b.Groups()):
        if g.GetName() == GROUP:
            for t in list(g.GetItems()):
                b.Delete(t)
            b.Delete(g)
    grp = pcbnew.PCB_GROUP(b)
    grp.SetName(GROUP)
    b.Add(grp)
    rep = dict(refused=refused, dropped=[], unplaced=[], floor_size=[], kept=[], moved=hidden)
    for s in sides:
        s.solve()
        rep["dropped"] += s.dropped
        rep["unplaced"] += [n for n in s.unplaced if ":" not in n]
        for i, a in enumerate(s.items):
            a.old = a.prev if (not a.fn or i in s.at) else None
        full = s.items
        s_items = [a for i, a in enumerate(full) if not a.fn or i in s.at]
        cur = None
        if len(s.at) == len(s_items) and all(a.old for a in s_items):
            t_items, t_groups, t_at = s.items, s.groups, s.at
            new = {k: t_at[i] for k, i in enumerate(sorted(t_at))}
            idx = {i: k for k, i in enumerate(sorted(t_at))}
            s.items, s.groups = [t_items[i] for i in sorted(t_at)], [[idx[i] for i in m if i in idx] for m in t_groups]
            cur = s.current()
            keep = cur is not None and s.score(cur) <= s.score(new) * 1.005 + .5
            s.items, s.groups, s.at = t_items, t_groups, t_at
        else:
            keep = False
        rep["kept"].append(bool(keep))
        for i, a in enumerate(full):
            t = a.text
            if i not in s.at:
                if not a.fn:                      # never hide it: it stays on the part, measure() fails, the report names it
                    style(t, s.back, *R["floor"], R); t.SetTextAngleDegrees(0); t.SetPosition(pcbnew.VECTOR2I(nm((a.body[0] + a.body[2]) / 2), nm((a.body[1] + a.body[3]) / 2)))
                continue
            r = s.at[i]
            if keep:
                t.SetVisible(True); t.SetLayer(silk_layer(s.back)); style(t, s.back, a.old["h"], mm(a.old["s"]), R)
                t.SetTextSize(pcbnew.VECTOR2I(a.old["w"], nm(a.old["h"]))); t.SetTextAngleDegrees(a.old["ang"]); t.SetPosition(pcbnew.VECTOR2I(*a.old["pos"]))
            else:
                style(t, s.back, float(r[9]), a.stroke if r[9] >= a.h - 1e-6 else R["floor"][1], R)
                t.SetTextAngleDegrees(float(r[5]))
                p = pcbnew.VECTOR2I(nm(float(r[0] - r[6])), nm(float(r[1] - r[7])))
                same = [a.old] if a.old else []
                if a.fn:                          # a function text counts as moved only when no old text of that name sat there
                    same = [v for k_, v in old.items() if isinstance(k_, tuple) and k_[1] == a.text.GetText() and k_[2] == s.back]
                rep["moved"] += not any(abs(v["pos"][0] - p.x) < 1000 and abs(v["pos"][1] - p.y) < 1000 and v["ang"] == round(float(r[5])) % 360 for v in same)
                t.SetPosition(p)
            if not a.fn and ((a.old["h"] if keep else s.at[i][9]) < a.h - 1e-6):
                rep["floor_size"].append(a.name)
            if a.fn:
                b.Add(t)
                grp.AddItem(t)
    if not len(list(grp.GetItems())):
        b.Delete(grp)
    if verbose:
        print("moved", rep["moved"], "| side kept as is", rep["kept"], "| no room", rep["unplaced"], "| function sets left out", rep["dropped"], "| refused", rep["refused"], "| at floor size", rep["floor_size"])
    return rep


def measure_functions(board, entries, reach):
    """Match each configured function to separate printed text near the declared part or pad."""
    texts = defaultdict(list)
    for text in function_texts(board):
        texts[text.GetLayer(), text.GetText()].append(ink(text))

    expected = defaultdict(list)
    for entry in entries:
        ref, text = entry["ref"], entry["text"]
        foot = board.FindFootprintByReference(ref)
        side = entry.get("side", "bottom" if foot.IsFlipped() else "top")
        pad = entry.get("pad")
        pads = [(p.GetNumber(), box(p.GetBoundingBox())) for p in foot.Pads()] if pad else []
        target = next(rect for number, rect in pads if number == pad) if pad else body(foot)
        owner = f"{ref}.{pad}" if pad else ref
        expected[silk_layer(side == "bottom"), text].append((owner, side, target, pad, pads))

    missing, pin_mismatch = [], []
    for key, targets in expected.items():
        printed = texts[key]
        options = sorted(
            (claim(glyph, target), i, j)
            for i, (_, _, target, _, _) in enumerate(targets)
            for j, glyph in enumerate(printed)
            if rgap(glyph, target) <= reach + .1
        )
        matched, used = set(), set()
        for _, i, j in options:
            if i in matched or j in used:
                continue
            matched.add(i)
            used.add(j)
            owner, _, _, pad, pads = targets[i]
            if pad:
                closest = min(pads, key=lambda p: claim(printed[j], p[1]))[0]
                if closest != pad:
                    pin_mismatch.append(f"{owner} '{key[1]}' sits at pad {closest}")
        for i, (owner, side, _, pad, _) in enumerate(targets):
            if i not in matched:
                missing.append(f"{owner} '{key[1]}' ({side})")
                if pad and len(used) < len(printed):
                    pin_mismatch.append(f"{owner} '{key[1]}' is outside the expected pad's label area")
    return missing, pin_mismatch


def measure(b, cfg=None):
    """Independent check on the real letter shapes. b is a board or a path."""
    b = pcbnew.LoadBoard(b) if isinstance(b, str) else b
    cfg = cfg or {}
    R = rules(cfg)
    drawing, omitted = assembly_locations(b, cfg)
    configured, refused = load_functions(b, cfg)
    missing, pin_mismatch = measure_functions(b, configured, R["reach"])
    res = dict(labels=0, functions=0, hidden=[], touch=[], close=[], merged=[], ambiguous=[], small=[], turned=[], intruder=[], pin_label=pin_mismatch, off_pattern=[], block_mixed=[], groups=0, min_text_gap=9.0, min_text_to_item=9.0,
               missing_functions=missing, refused_functions=refused, assembly_drawing=drawing, omitted_refdes={})
    for back in (False, True):
        F = [f for f in b.GetFootprints() if f.IsFlipped() == back and prefix(f.GetReference()) not in R["ignore"]]
        B = {f.GetReference(): body(f) for f in F}
        L = []
        for f in sorted(F, key=lambda f: f.GetReference()):
            t = f.Reference()
            if not t.IsVisible() or t.GetLayer() != silk_layer(back):
                ref = f.GetReference()
                if ref in omitted and (not t.IsVisible() or t.GetLayer() not in (pcbnew.F_SilkS, pcbnew.B_SilkS)):
                    res["omitted_refdes"][ref] = omitted[ref]
                else:
                    res["hidden"].append(ref)
            else:
                L.append((f.GetReference(), t))
        res["labels"] += len(L)
        extra = [("fn " + t.GetText(), t) for t in function_texts(b) if t.GetLayer() == silk_layer(back)]
        res["functions"] += len(extra)
        geo = [(n, t, ink(t), glyphs(t), round(t.GetTextAngleDegrees()) % 180 == 0, mm(t.GetTextHeight())) for n, t in L + extra]
        obs = [(q, d, c) for q, d, c in obstacles(b, back, R) if c != "via"]
        for n, t, q, poly, flat, h in geo:
            if h < R["floor"][0] - 1e-6 or mm(t.GetTextThickness()) < R["floor"][1] - 1e-6:
                res["small"].append(n)
            if reads_wrong(t, back):
                res["turned"].append(n)
            for o, d, c in obs:
                if c != "body" and not hit(q, o):
                    res["min_text_to_item"] = min(res["min_text_to_item"], rgap(q, o))
                if hit(q, o):
                    s = pcbnew.SHAPE_POLY_SET(); s.NewOutline()
                    for x, y in ((o[0], o[1]), (o[2], o[1]), (o[2], o[3]), (o[0], o[3])):
                        s.Append(nm(x), nm(y))
                    s.BooleanIntersection(poly)
                    if s.OutlineCount():
                        res["touch"].append(f"{n} on {d}")
            if n in B:
                own = claim(q, B[n])
                o = min(((claim(q, v), k) for k, v in B.items() if k != n), default=(9, ""))
                if o[0] < own - .02:
                    res["ambiguous"].append(f"{n} (reads as {o[1]}: {o[0]:.2f} against {own:.2f})")
        for i, (n, t, q, poly, flat, h) in enumerate(geo):
            for n2, t2, q2, poly2, flat2, h2 in geo[:i]:
                gx, gy = max(q[0] - q2[2], q2[0] - q[2]), max(q[1] - q2[3], q2[1] - q[3])
                if gx > 2 or gy > 2:
                    continue
                if gx < .15 and gy < .15 and poly.Collide(poly2, nm(.149)):
                    res["close"].append(f"{n2} / {n}")
                res["min_text_gap"] = min(res["min_text_gap"], max(gx, gy, 0) if max(gx, gy) > 0 else 0.0)
                along, across = (gx, gy) if flat else (gy, gx)
                k = min(h, h2)
                if flat == flat2 and across < -.35 * k and along < R["word"] * k - .02:
                    res["merged"].append(f"{n2} / {n} ({along:.2f} mm)")
        its = []
        for f in F:
            a = Item(); a.fn, a.fp, a.rot, a.h, a.name = None, f.GetFPIDAsString(), round(f.GetOrientationDegrees()), 0, f.GetReference()
            a.c = mm(f.GetPosition().x), mm(f.GetPosition().y)
            its.append(a)
        pos = {n: (q, not flat) for n, t, q, poly, flat, h in geo}
        hs = {n: h for n, t, q, poly, flat, h in geo}
        grp = rows(its)
        for m in grp:
            m = [its[i].name for i in m if its[i].name in pos]
            res["groups"] += 1
            _, k = off_pattern([(B[n], *pos[n]) for n in m])
            if k:
                top = Counter(k).most_common(1)[0][0]
                res["off_pattern"] += [n for n, v in zip(m, k) if v != top]
        for a in its:
            a.h = hs.get(a.name, 0)
        for g, others in blocks(its, grp, (cfg or {}).get("rules", {}).get("block_gap", RULES["block_gap"])).items():
            mine = {pos[its[i].name][1] for i in grp[g] if its[i].name in pos}
            for h_ in others:
                if h_ > g and mine and {pos[its[i].name][1] for i in grp[h_] if its[i].name in pos} != mine:
                    res["block_mixed"].append(f"{its[grp[g][0]].name}.. / {its[grp[h_][0]].name}..")
        # a label inside the line of labels of a row it does not belong to
        row = lambda n: (lambda q, v: np.array([*q, 0, 270 if v else 0, 0, 0, 0, hs[n]]))(*pos[n])
        idx = {a.name: i for i, a in enumerate(its)}
        for n, (q, v) in pos.items():
            if n not in idx:
                continue
            a = its[idx[n]]
            near = [j for j, c in enumerate(its) if c is not a and abs(c.c[0] - a.c[0]) < 12 and abs(c.c[1] - a.c[1]) < 12]
            hitrow = [(its[j].name, its[k].name) for j, k in line_pairs(its, idx[n], near) if its[j].name in pos and its[k].name in pos and between(np.array([q]), np.array([270 if v else 0]), np.array([hs[n]]), row(its[j].name), row(its[k].name))[0]]
            if hitrow:
                res["intruder"].append(f"{n} in the label line of {hitrow[0][0]}/{hitrow[0][1]}")
    res["min_text_gap"], res["min_text_to_item"] = round(res["min_text_gap"], 3), round(res["min_text_to_item"], 3)
    res["ok"] = not any(res[k] for k in ("hidden", "touch", "close", "merged", "ambiguous", "small", "turned", "intruder", "pin_label", "missing_functions", "refused_functions"))
    return res


def show(r):
    for k, v in r.items():
        if k == "min_text_gap":
            v = f"{v} mm (between two labels)"
        print(f"  {k:12}", v if not isinstance(v, list) else f"{len(v)}  {v[:60]}")


if __name__ == "__main__":
    A = sys.argv
    arg = lambda k: A[A.index(k) + 1] if k in A else None
    cfg = json.load(open(arg("--config"))) if arg("--config") else {}
    path, rep = A[1], None
    if arg("--write"):
        b = pcbnew.LoadBoard(path)
        rep = label(b, cfg)
        path = arg("--write")
        pcbnew.SaveBoard(path, b, True)
    m = measure(path, cfg)
    show(m)
    if arg("--report"):
        json.dump(dict(placed=rep, measured=m), open(arg("--report"), "w"), indent=1)
    sys.exit(not m["ok"])
