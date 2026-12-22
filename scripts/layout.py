#!/usr/bin/env python3
"""Placement and silkscreen work in four modes with hard change limits, self-review and A/B/C comparison.
Works on any KiCad board. The input board is never written.

  layout.py BOARD --mode review|label|placement|full --out DIR [--config C.json] [--netlist X.net]
            [--baseline BASE] [--render] [--3d]

  review     measure only: labels, density, spacing, classification, self-review. No design change.
  label      references and verified function texts only. board_diff must show no other change, else REJECTED.
  placement  placement_refine.py moves (logged with reasons), then labels. No side change, no netlist change.
  full       A = input, B = label only from A, C = placement from B. Every version measured the same way;
             C is kept only when it is valid and better than B, otherwise the result is B (no physical change).

Every mode runs the tool a second time on its own result: a stable result changes nothing (T20/T35).
Config keys: functions (silk_refdes), rules (silk_refdes), classes (classify), density, placement, keepouts.
Outputs in DIR: A/B/C boards, report.json, report.md, heat-*.png, render-*.png, moves.json."""
import json, os, re, shutil, subprocess, sys, time
from collections import Counter
from pathlib import Path
import numpy as np
import pcbnew
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from silk_refdes import label, measure, mm, prefix, screw
from classify import classify, summary as cls_summary
from density import analyse, draw, strip
from board_diff import diff, enforce, require_unrouted, summary as diff_summary
from placement_refine import refine, Board, RULES as PRULES
from placement_audit import links, models

HARD_LABEL = ("hidden", "touch", "close", "merged", "ambiguous", "small", "turned", "intruder",
              "pin_label", "missing_functions", "refused_functions")


def load(p):
    return pcbnew.LoadBoard(p)


def save(b, p):
    pcbnew.SaveBoard(p, b, True)
    return p


def gap_stats(b):
    """Courtyard gaps per part to the nearest part on the same side (bounding boxes)."""
    B = Board(b, {}, {**PRULES}, {})
    g = []
    for i, r in enumerate(B.refs):
        if B.is_screw[i] or prefix(r) == "FID":
            continue
        g.append(float(B.gaps(i, np.array([B.xy[i, 0]]), np.array([B.xy[i, 1]]))[0][0]))
    g = np.array(g)
    Q = B.absq(np.arange(len(B.refs)))
    ov = []                                              # courtyard pairs with overlap area > 0 (touching is not overlap)
    for side in set(B.side):
        I = [i for i in range(len(B.refs)) if B.side[i] == side and not B.is_screw[i]]
        q = Q[I]
        w = np.minimum(q[:, None, 2], q[None, :, 2]) - np.maximum(q[:, None, 0], q[None, :, 0])
        h = np.minimum(q[:, None, 3], q[None, :, 3]) - np.maximum(q[:, None, 1], q[None, :, 1])
        a, c = np.nonzero(np.triu((w > 1e-6) & (h > 1e-6), 1))
        ov += sorted(f"{B.refs[I[x]]}/{B.refs[I[y]]}" for x, y in zip(a, c))
    banned = []                                          # pads whose copper reaches into a rule area that forbids tracks
    try:
        from shapely.geometry import box as sbox
        for r in B.refs:
            x, y = B.xy[B.ix[r]]
            for (px, py, _), q in zip(B.pads[r], B.padbox[r]):
                if any(sbox(x + q[0], y + q[1], x + q[2], y + q[3]).intersection(P).area > 1e-6 for _, P in B.areas):
                    banned.append(r)
                    break
    except ImportError:
        banned = None
    return dict(overlaps=ov, pads_in_rule_area=banned, parts=len(g), min=round(float(g.min()), 3), median=round(float(np.median(g)), 3), below_0_10=int((g < .1).sum()), below_0_25=int((g < .25).sum()), below_0_50=int((g < .5).sum()))


BIDIR = re.compile(r"bidir|bi-dir|_BiDi|(SMAJ|SMBJ|SMCJ|SMDJ|P4SMA|P6SMB|1\.5SMC|P6KE|1\.5KE|SMF|SA|5KP|15KP)\d+(\.\d+)?CA\b|ESD\w*BI", re.I)


def nonpolar(f):
    """Bidirectional TVS by explicit evidence only: footprint name or value (manufacturer suffix CA). A diode without
    that evidence stays polar (seen: 12 SMBJ33CA reported as missing a cathode mark they cannot have)."""
    return bool(BIDIR.search(f.GetFPIDAsString()) or BIDIR.search(f.GetValue()))


def polarity(b):
    """Parts with a polarity or pin 1 whose footprint draws nothing on its own silkscreen side."""
    out = []
    for f in b.GetFootprints():
        k = prefix(f.GetReference())
        pol = k in ("D", "U", "Q", "IC", "Y", "J") or "CP_" in f.GetFPIDAsString()
        if k == "D" and nonpolar(f):
            pol = False                                  # bidirectional TVS: both ways are right, no cathode mark exists
        if not pol or screw(f):
            continue
        lay = pcbnew.B_SilkS if f.IsFlipped() else pcbnew.F_SilkS
        if not any(g.GetLayer() == lay for g in f.GraphicalItems() if not isinstance(g, pcbnew.PCB_TEXT)):
            out.append(f.GetReference())
    return sorted(out)


def metrics(b, cfg, netfile, cls=None):
    t0 = time.time()
    cls = cls or classify(b, netfile, cfg)
    m = measure(b, cfg)
    d = analyse(b, cls, cfg)
    n, c = links(b)
    side = Counter("bottom" if f.IsFlipped() else "top" for f in b.GetFootprints() if not screw(f) and prefix(f.GetReference()) != "FID")
    out = dict(parts=sum(side.values()), per_side=dict(side), labels=m, functions_refused=m["refused_functions"],
               density=strip(d), gaps=gap_stats(b), wire_mst_mm=round(sum(n.values()), 1), no_3d_model=models(b), polarity_unmarked=polarity(b),
               mobility=cls_summary(cls)[0], uncertain_roles=len(cls_summary(cls)[1]), seconds=round(time.time() - t0, 1))
    out["label_failures"] = sum(len(m[k]) for k in HARD_LABEL)
    return out, d, cls


def rank(x):
    """Compare candidates after the hard checks, prioritizing room for assembly."""
    L, g = x["labels"], x["gaps"]
    pin = sum(v["hot"] and sum(h["pinch"] for h in v["hot"] if h["cause"] == "placement") or 0 for v in x["density"].values())
    return (g["below_0_10"], g["below_0_25"], round(pin, 3), x["label_failures"], len(L["off_pattern"]) + len(L["block_mixed"]))


def self_review(cur, base=None, d=None, log=None, mode="review"):
    """Checklist of the review questions, answered from measurements. Status: PASS, WARN, FAIL, NOT VERIFIED."""
    L, R = cur["labels"], []
    def add(q, ok, ev, warn=False):
        R.append(dict(check=q, status="PASS" if ok else ("WARN" if warn else "FAIL"), evidence=ev))
    hot = {s: Counter(h["cause"] for h in v["hot"]) for s, v in cur["density"].items()}
    add("Crowded areas caused by placement", not any(v.get("placement") for v in hot.values()), f"crowded windows by cause {hot}", warn=True)
    add("Two codes that read as one", not L["merged"], f"{len(L['merged'])} {L['merged'][:6]}")
    add("Required references are visible and readable", not (L["hidden"] or L["touch"] or L["close"] or L["small"]), f"labels {L['labels']}, missing {L['hidden'][:5]}, on items {L['touch'][:5]}, too close {L['close'][:5]}, small {L['small'][:5]}")
    if L["omitted_refdes"]:
        R.append(dict(check="Assembly drawing locates omitted references", status="NOT VERIFIED",
                      evidence=f"{L['assembly_drawing']}: {L['omitted_refdes']}"))
    add("Ambiguous labels (owner, row intruder)", not (L["ambiguous"] or L["intruder"]), f"ambiguous {L['ambiguous'][:5]}, intruder {L['intruder'][:5]}")
    add("Reading direction and block orientation", not L["turned"] and not L["block_mixed"], f"turned {L['turned'][:5]}, mixed blocks {L['block_mixed']}", warn=not L["turned"])
    add("Repeated rows use one label pattern", not L["off_pattern"], f"{len(L['off_pattern'])} exceptions {L['off_pattern'][:12]}", warn=True)
    add("Function labels verified against pads and nets",
        not (L["pin_label"] or cur["functions_refused"] or L["missing_functions"]),
        f"missing {L['missing_functions'][:4]}, refused {cur['functions_refused'][:4]}, pin mismatch {L['pin_label'][:4]}")
    R.append(dict(check="Polarity and pin 1 match the part and pad", status="NOT VERIFIED",
                  evidence=f"no footprint silk graphics: {cur['polarity_unmarked'][:10]}; compare marks, datasheet and CPL"))
    R.append(dict(check="Height and access after assembly", status="NOT VERIFIED",
                  evidence=f"no 3D model file: {cur['no_3d_model']}; check enclosure and tool access in CAD"))
    if base is not None and d is not None:
        pl = d.get("placement", [])
        moved = {m["ref"] for m in pl}
        logged = {m["ref"] for m in (log or [])}
        add("Every moved part has a logged reason", moved <= logged, f"moved {len(moved)}, without reason {sorted(moved - logged)[:10]}")
        sided = {m["ref"] for m in (log or []) if m.get("op") == "side"}          # rebalance logs these, with a reason each
        bad_side = [m["ref"] for m in pl if m["side"] and m["ref"] not in sided]
        add("No layer transition", not bad_side, f"side changes without a logged side-balance reason {bad_side}; logged {len(sided)}")
        flipped = {m["ref"] for m in (log or []) if m.get("op") == "side"}       # a side change mirrors the angle by itself
        rot = [m["ref"] for m in pl if m["rotated"] and m["ref"] not in flipped]
        add("No rotation change", not rot, f"rotated {rot} (side changes excluded: {len(flipped)})", warn=True)
        fixed = ("nets", "footprint", "pad_geometry", "value", "netlist", "routing", "added", "removed") + (() if mode == "grow" else ("outline", "zones"))
        add("Netlist, footprints, outline, copper unchanged" if mode != "grow" else "Netlist, footprints, copper unchanged (outline and zones may scale)",
            not any(k in d for k in fixed), str({k: d[k] for k in fixed if k in d})[:200])
        w0, w1 = base["wire_mst_mm"], cur["wire_mst_mm"]
        lim = 1.005 if mode != "grow" else 1.005 * max((log or [{}])[0].get("scale", [1, 1]))
        add("Total signal wire (MST) not longer than expected", w1 <= w0 * lim, f"{w0} -> {w1} mm (limit x{lim:.3f})", warn=True)
        for s in ("top", "bottom"):
            a, b_ = base["density"][s]["scales"], cur["density"][s]["scales"]
            k = list(a)[min(1, len(a) - 1)]
            add(f"Local density {s}: pinch p90 and max not worse", b_[k]["pinch"]["p90"] <= a[k]["pinch"]["p90"] + 1e-3 and b_[k]["pinch"]["max"] <= a[k]["pinch"]["max"] + 1e-3,
                f"p90 {a[k]['pinch']['p90']} -> {b_[k]['pinch']['p90']}, max {a[k]['pinch']['max']} -> {b_[k]['pinch']['max']}", warn=True)
        add("Smallest courtyard gap not smaller", cur["gaps"]["min"] >= base["gaps"]["min"] - 1e-6, f"{base['gaps']['min']} -> {cur['gaps']['min']}")
        new = sorted(set(cur["gaps"].get("overlaps", [])) - set(base["gaps"].get("overlaps", [])))
        newp = sorted(set(cur["gaps"].get("pads_in_rule_area") or []) - set(base["gaps"].get("pads_in_rule_area") or []))
        add("No new pad copper in isolation rule areas", not newp, f"new: {newp}" if newp else "none new")
        add("No new courtyard overlap", not new, f"new: {new}" if new else f"{len(cur['gaps'].get('overlaps', []))} (all present before)")
    return R


def render(path, out, tag, three=False):
    """Same settings for every version: 2D both sides, silkscreen only, components only; 3D when asked."""
    jobs = {f"{tag}-top": "F.Cu,F.Mask,F.Silkscreen,F.Fab,Edge.Cuts", f"{tag}-bottom": "B.Cu,B.Mask,B.Silkscreen,B.Fab,Edge.Cuts",
            f"{tag}-silk-top": "F.Silkscreen,Edge.Cuts", f"{tag}-silk-bottom": "B.Silkscreen,Edge.Cuts",
            f"{tag}-parts-top": "F.Fab,F.Courtyard,Edge.Cuts", f"{tag}-parts-bottom": "B.Fab,B.Courtyard,Edge.Cuts"}
    P = []
    for name, layers in jobs.items():
        cmd = ["kicad-cli", "pcb", "export", "svg", path, "-o", f"{out}/{name}.svg", "--mode-single", "--page-size-mode", "2", "--exclude-drawing-sheet", "--layers", layers]
        if "bottom" in name:
            cmd.append("--mirror")
        P.append(subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    if three:
        for side in ("top", "bottom"):
            P.append(subprocess.Popen(["kicad-cli", "pcb", "render", path, "-o", f"{out}/{tag}-3d-{side}.png", "--side", side, "--width", "1600", "--height", "1200", "--quality", "basic"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    for p in P:
        p.wait(timeout=180)
    Q = [subprocess.Popen(["rsvg-convert", "-h", "1600", "-b", "white", f"{out}/{n}.svg", "-o", f"{out}/{n}.png"]) for n in jobs if os.path.exists(f"{out}/{n}.svg")]
    for q in Q:
        q.wait(timeout=120)
    for n in jobs:
        if os.path.exists(f"{out}/{n}.svg"):
            os.remove(f"{out}/{n}.svg")


def label_rank(m):
    L = m
    return (sum(len(L[k]) for k in HARD_LABEL), len(L["off_pattern"]) + len(L["block_mixed"]), -L["min_text_gap"])


def label_only(src, dst, cfg, runs=3):
    """Label until a run moves nothing (converged) or `runs` runs; keep the best measured run, not the last one."""
    b = load(src)
    rep = label(b, cfg, verbose=False)
    save(b, dst)
    best = (label_rank(measure(load(dst), cfg)), rep)
    moved = rep["moved"]
    for n in range(1, runs):
        b = load(dst)
        r = label(b, cfg, verbose=False)
        moved = r["moved"]
        if not moved:
            break
        tmp = f"{dst[:-10]}.label{n + 1}.kicad_pcb"
        save(b, tmp)
        k = label_rank(measure(load(tmp), cfg))
        if k <= best[0]:                 # not worse: follow it toward the fixed point (an equal run that was dropped
            best = (k, r)                # made every later run start from the same place and never converge)
            shutil.copy(tmp, dst)
        else:
            os.remove(tmp)
            break                        # worse: keep the best and stop
        os.remove(tmp)
    rep = dict(best[1], runs=n + 1 if runs > 1 else 1)
    d = diff(load(src), load(dst))
    rep2 = label(load(dst), cfg, verbose=False)
    return rep, d, enforce(d, "label"), rep2["moved"]


def placement(src, dst, cfg, netfile, ref_metrics):
    """Refine, label, measure; up to `outer` rounds; the best valid round is kept (never simply the last one)."""
    outer = cfg.get("placement", {}).get("outer", 3)
    best, cur, logs, hist = (rank(ref_metrics), src, []), src, [], []
    for it in range(outer):
        b = load(cur)
        cls = classify(b, netfile, cfg)
        log = refine(b, cls, cfg, measure(b, cfg), analyse(b, cls, cfg), verbose=False)
        if not log:
            break
        label(b, cfg, verbose=False)
        tmp = save(b, f"{dst[:-10]}.round{it + 1}.kicad_pcb")
        x = metrics(load(tmp), cfg, netfile)[0]
        logs = logs + [dict(m, outer_round=it + 1) for m in log]
        hist.append(dict(round=it + 1, moves=len(log), rank=rank(x)))
        if valid(x, ref_metrics) and rank(x) < best[0]:
            best = (rank(x), tmp, list(logs))
        cur = tmp
    _, path, keep = best if len(best) == 3 and best[1] != src else (None, src, [])
    shutil.copy(path, dst)
    d = diff(load(src), load(dst))
    c2 = load(dst)
    cls2 = classify(c2, netfile, cfg)
    again = refine(c2, cls2, cfg, measure(c2, cfg), analyse(c2, cls2, cfg), verbose=False)
    return keep, d, enforce(d, "placement", cfg.get("placement", {}).get("allow_side", False)), len(again), hist


def restructure(src, dst, cfg, netfile, ref_metrics, kind):
    """D = side balance, E = side balance + board growth; then labels and the refine rounds. Returns like placement()."""
    from rebalance import rebalance
    from grow import grow
    b = load(src)
    cls = classify(b, netfile, cfg)
    log = rebalance(b, cls, cfg, netfile, verbose=False)
    info = dict(rebalance=getattr(b, "_rebalance", {}))
    if kind == "grow":
        need = info["rebalance"].get("grow_needed")
        s_ = cfg.get("grow", {}).get("scale") or (need or {}).get("scale")
        if s_ and s_ > 1.0:
            g = grow(b, s_, cls, cfg, netfile, verbose=False)
            for m in g:
                m["scale"] = b._grow["scale"]
            log = [dict(ref="(board)", op="grow-info", scale=b._grow["scale"], trigger="outline grown")] + log + g
            info["grow"] = b._grow
    tmp = save(b, f"{dst[:-10]}.pre.kicad_pcb")
    lab = f"{dst[:-10]}.lab.kicad_pcb"
    label_only(tmp, lab, cfg)
    os.remove(tmp)
    keep, _, _, _, hist = placement(lab, dst, cfg, netfile, metrics(load(lab), cfg, netfile)[0])
    os.remove(lab)
    d = diff(load(src), load(dst))
    full = log + keep
    allowed = enforce(d, "placement", allow_side=True)
    if kind == "grow":
        allowed = [k for k in allowed if k not in ("outline", "zones", "other_drawings")]
    c2 = load(dst)
    cls2 = classify(c2, netfile, cfg)
    again = refine(c2, cls2, cfg, measure(c2, cfg), analyse(c2, cls2, cfg), verbose=False)
    return full, d, allowed, len(again), hist, info


def valid(x, ref):
    """No new hard label failure type and no smaller courtyard gap than the reference."""
    L, R = x["labels"], ref["labels"]
    return all(len(L[k]) <= len(R[k]) for k in HARD_LABEL) and x["gaps"]["min"] >= ref["gaps"]["min"] - 1e-6


def md(rep):
    L = [f"# Layout report ({rep['mode']})", ""]
    for name, v in rep["versions"].items():
        x = v["metrics"]
        L.append(f"## {name}: {v.get('note', '')}")
        L.append(f"- parts {x['parts']} {x['per_side']}; labels {x['labels']['labels']}, function labels {x['labels']['functions']}; hard label failures {x['label_failures']}")
        L.append(f"- off pattern {len(x['labels']['off_pattern'])}, mixed blocks {len(x['labels']['block_mixed'])}, min text gap {x['labels']['min_text_gap']} mm")
        L.append(f"- courtyard gaps {x['gaps']}; wire MST {x['wire_mst_mm']} mm")
        for s, dd in x["density"].items():
            L.append(f"- density {s}: cover {dd['cover']}, crowded windows {Counter(h['cause'] for h in dd['hot'])}")
        if "diff" in v:
            L.append(f"- change against {v['against']}: {v['diff']}; not allowed: {v.get('violations') or 'none'}; second run moves {v.get('second_run')}")
        for c in v.get("review", []):
            L.append(f"  - [{c['status']}] {c['check']}: {c['evidence']}")
        L.append("")
    L.append(f"Result: {rep['result']}")
    return "\n".join(L)


def link_project_dirs(board, out):
    """Versions are saved in `out`, where KiCad reads ${KIPRJMOD} as `out`. Link the project folders that model paths
    name (e.g. 3dmodels) so renders and checks see the same models as the project (seen: 6 models missing in renders)."""
    src = os.path.dirname(os.path.abspath(board))
    if os.path.abspath(out) == src:
        return
    for f in load(board).GetFootprints():
        for m in f.Models():
            p = m.m_Filename
            if p.startswith("${KIPRJMOD}/"):
                top = p[len("${KIPRJMOD}/"):].split("/")[0]
                dst = os.path.join(out, top)
                if os.path.exists(os.path.join(src, top)) and not os.path.lexists(dst):
                    os.symlink(os.path.join(src, top), dst)


def run(board, mode, out, cfg=None, netfile=None, baseline=None, rend=False, three=False):
    cfg = cfg or {}
    output = Path(out)
    if output.is_dir():
        # Every direct child can be a generated board, report, render, or project link.
        for source in (board, baseline, netfile):
            if source is None:
                continue
            source = Path(source)
            if source.is_file() and any(p.is_file() and p.samefile(source) for p in output.iterdir()):
                raise ValueError(f"Output directory may overwrite input {source}. Choose a separate --out directory.")
    input_board = load(board)
    if mode in ("placement", "full", "rebalance", "grow"):
        require_unrouted(input_board)
    os.makedirs(out, exist_ok=True)
    os.environ.setdefault("KIPRJMOD", os.path.dirname(os.path.abspath(board)))   # versions live in `out`; project models stay where the project is
    A = save(input_board, f"{out}/A.kicad_pcb")
    link_project_dirs(board, out)
    for f in ("fp-lib-table", "sym-lib-table"):
        if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(board)), f)):
            shutil.copy(os.path.join(os.path.dirname(os.path.abspath(board)), f), out)
    rep = dict(mode=mode, input=os.path.abspath(board), versions={})
    a, da, cls = metrics(load(A), cfg, netfile)
    base = metrics(load(baseline), cfg, netfile)[0] if baseline else None
    rep["versions"]["A"] = dict(path=A, note="input", metrics=a, review=self_review(a, base, diff(load(baseline), load(A)) if baseline else None, None))
    draw(f"{out}/heat-A.png", da)
    result = "A"
    if mode in ("label", "full"):
        Bp = f"{out}/B.kicad_pcb"
        rep_l, d, bad, again = label_only(A, Bp, cfg)
        bm, db, _ = metrics(load(Bp), cfg, netfile)
        rep["versions"]["B"] = dict(path=Bp, note="labels only, physical data of A", metrics=bm, diff=diff_summary(d), against="A", violations=bad, second_run=again,
                                    label_report={k: v for k, v in rep_l.items() if k != "kept"}, review=self_review(bm, a, d, [], "label"))
        draw(f"{out}/heat-B.png", db)
        result = "B" if not bad else "A (B rejected: forbidden change in label mode)"
    if mode == "placement" or (mode == "full" and result == "B"):
        src = f"{out}/B.kicad_pcb" if mode == "full" else A
        Cp = f"{out}/C.kicad_pcb"
        ref = rep["versions"]["B"]["metrics"] if mode == "full" else a
        log, d, bad, again, hist = placement(src, Cp, cfg, netfile, ref)
        with open(f"{out}/moves.json", "w", encoding="utf-8") as move_file:
            json.dump(log, move_file, indent=1)
        cm, dc, _ = metrics(load(Cp), cfg, netfile)
        rev = self_review(cm, ref, d, log, "placement")
        hard = ("Every moved part has a logged reason", "No layer transition", "Netlist, footprints, outline, copper unchanged", "Smallest courtyard gap not smaller", "No new courtyard overlap", "No new pad copper in isolation rule areas")
        fails = [c for c in rev if c["status"] == "FAIL" and c["check"] in hard] + ([] if valid(cm, ref) else [dict(check="new hard label failure")])
        better = rank(cm) < rank(ref)
        rep["versions"]["C"] = dict(path=Cp, note="placement refine + labels", metrics=cm, diff=diff_summary(d), against="B" if mode == "full" else "A", violations=bad,
                                    second_run=again, moves=len({m['ref'] for m in log}), review=rev, rank=dict(C=rank(cm), ref=rank(ref)), rounds=hist)
        draw(f"{out}/heat-C.png", dc)
        if bad or fails:
            result = (result if mode == "full" else "A") + f" (C rejected: {bad or [c['check'] for c in fails]})"
        elif not d.get("placement"):
            result = (result if mode == "full" else "A") + (f" (placement: {len(hist)} round(s) with moves, none valid and better than its input: kept unchanged)" if hist else " (placement found no move that fixes a measured problem)")
        elif not better:
            result = (result if mode == "full" else "A") + " (C not better than its input: physical change not justified)"
        else:
            result = "C"
    if mode in ("rebalance", "grow"):
        tag = "D" if mode == "rebalance" else "E"
        Xp = f"{out}/{tag}.kicad_pcb"
        log, d, bad, again, hist, info = restructure(A, Xp, cfg, netfile, a, mode)
        with open(f"{out}/moves-{tag}.json", "w", encoding="utf-8") as move_file:
            json.dump(log, move_file, indent=1)
        xm, dx, _ = metrics(load(Xp), cfg, netfile)
        rev = self_review(xm, a, d, log, mode)
        hard = ("Every moved part has a logged reason", "No layer transition", "Smallest courtyard gap not smaller", "No new courtyard overlap",
                "No new pad copper in isolation rule areas", "Netlist, footprints, outline, copper unchanged", "Netlist, footprints, copper unchanged (outline and zones may scale)")
        fails = [c for c in rev if c["status"] == "FAIL" and c["check"] in hard] + ([] if valid(xm, a) else [dict(check="new hard label failure")])
        growth = info.get("grow", {})
        if growth.get("proximity_over") or growth.get("unresolved"):
            fails.append(dict(check="unresolved growth or proximity constraints"))
        rep["versions"][tag] = dict(path=Xp, note="side balance" + (" + board growth" if mode == "grow" else "") + " + refine + labels", metrics=xm,
                                    diff=diff_summary(d), against="A", violations=bad, second_run=again, review=rev, info=info,
                                    rank=dict(**{tag: rank(xm)}, ref=rank(a)), rounds=hist,
                                    moves=dict(side=sum(m.get("op") == "side" for m in log), grow=sum(m.get("op") == "grow" for m in log), refine=sum(m.get("op") in ("single", "respace") for m in log)))
        draw(f"{out}/heat-{tag}.png", dx)
        if bad or fails:
            result = f"A ({tag} rejected: {bad or [c['check'] for c in fails]})"
        elif not rank(xm) < rank(a):
            result = f"A ({tag} not better than its input)"
        else:
            result = tag
    rep["result"] = result
    with open(f"{out}/report.json", "w", encoding="utf-8") as report_file:
        json.dump(rep, report_file, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    (output / "report.md").write_text(md(rep), encoding="utf-8")
    if rend:
        for k, v in rep["versions"].items():
            render(v["path"], out, k, three)
    return rep


if __name__ == "__main__":
    A_ = sys.argv
    arg = lambda k: A_[A_.index(k) + 1] if k in A_ else None
    cfg = json.load(open(arg("--config"))) if arg("--config") else {}
    rep = run(A_[1], arg("--mode") or "review", arg("--out") or "layout-out", cfg, arg("--netlist"), arg("--baseline"), "--render" in A_, "--3d" in A_)
    print(md(rep))
