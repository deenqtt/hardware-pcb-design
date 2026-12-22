#!/usr/bin/env python3
"""Regression tests T13-T40 for layout.py, placement_refine.py, classify.py, density.py, board_diff.py on synthetic boards.
No project data.   python3 test_layout.py [-k T2]      (test_silk_refdes.py holds the label cases T01-T12 style)"""
import os, tempfile, unittest
from pathlib import Path
import numpy as np
import pcbnew
from test_silk_refdes import board, copy, put, R06, C08, SO8, M3, HDR
from silk_refdes import label, measure, mm, nm, vertical, RULES as SR
from classify import classify
from board_diff import diff, enforce
from placement_refine import refine, Board, RULES as PR
from density import analyse
from placement_audit import models

XT = "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm"


def nets(b, spec):
    for ref, pad, net in spec:
        n = b.FindNet(net)
        if not n:
            n = pcbnew.NETINFO_ITEM(b, net); b.Add(n)
        next(p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == pad).SetNet(n)


def pos(b):
    return {f.GetReference(): (round(mm(f.GetPosition().x), 4), round(mm(f.GetPosition().y), 4), f.IsFlipped()) for f in b.GetFootprints()}


def pullups(n, x0, y0, pitch, side="F", rot=90, start=1):
    """n pull resistors in a row: pad 1 on +3V3, pad 2 on its own signal going to a header pin far away."""
    parts = [(f"R{start + i}", R06, x0 + pitch * i, y0, rot, side) for i in range(n)]
    sig = [(f"R{start + i}", "1", "+3V3") for i in range(n)] + [(f"R{start + i}", "2", f"S{start + i}") for i in range(n)]
    return parts, sig


def cluster(b_parts, extra=()):
    """A tight group of resistors whose signals go to a header: movable parts with room around them."""
    return b_parts


class Modes(unittest.TestCase):
    def test_label_rejects_modified_pad_with_same_library_id(self):
        before = board([("R1", R06, 10, 10, 0, "F")])
        after = copy(before)
        pad = after.FindFootprintByReference("R1").FindPadByNumber("1")
        pad.SetSize(pcbnew.VECTOR2I(nm(8), nm(8)))
        pad.SetPosition(pcbnew.VECTOR2I(nm(25), nm(25)))
        self.assertIn("pad_geometry", enforce(diff(before, after), "label"))

    def test_layout_output_cannot_overwrite_input_or_alias(self):
        from layout import run

        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            for filename, alias in (("B.kicad_pcb", False), ("original.kicad_pcb", True)):
                with self.subTest(filename=filename):
                    out = directory / filename.split(".")[0]
                    out.mkdir()
                    source = out / filename
                    b = board([("R1", R06, 10, 10, 0, "F")])
                    b.FindFootprintByReference("R1").Reference().SetVisible(False)
                    pcbnew.SaveBoard(str(source), b)
                    if alias:
                        os.link(source, out / "B.kicad_pcb")
                    original = source.read_bytes()
                    with self.assertRaisesRegex(ValueError, "overwrite"):
                        run(str(source), "label", str(out))
                    self.assertEqual(source.read_bytes(), original)
                    self.assertFalse((out / "A.kicad_pcb").exists())

    def test_layout_rejects_physical_modes_on_routed_board(self):
        from layout import run
        from rebalance import rebalance

        b = board([("R1", R06, 10, 10, 0, "F")])
        track = pcbnew.PCB_TRACK(b)
        track.SetStart(pcbnew.VECTOR2I(nm(10), nm(10)))
        track.SetEnd(pcbnew.VECTOR2I(nm(11), nm(10)))
        track.SetWidth(nm(.2))
        b.Add(track)
        with self.assertRaisesRegex(ValueError, "tracks or vias"):
            refine(b, classify(b), verbose=False)
        with self.assertRaisesRegex(ValueError, "tracks or vias"):
            rebalance(b, verbose=False)
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "input.kicad_pcb"
            pcbnew.SaveBoard(str(source), b)
            out = Path(d) / "out"
            for mode in ("placement", "full", "rebalance", "grow"):
                with self.subTest(mode=mode):
                    with self.assertRaisesRegex(ValueError, "tracks or vias"):
                        run(str(source), mode, str(out))
            self.assertFalse(out.exists())
            self.assertEqual(run(str(source), "label", str(out))["result"], "B")

    def test_model_file_does_not_verify_height_or_access(self):
        from layout import metrics, self_review

        with tempfile.TemporaryDirectory() as d:
            model = Path(d) / "invalid.step"
            model.write_text("this is not a valid STEP model")
            b = board([("R1", R06, 10, 10, 0, "F")])
            f = b.FindFootprintByReference("R1")
            f.Models().clear()
            m = pcbnew.FP_3DMODEL()
            m.m_Filename = str(model)
            f.Add3DModel(m)
            checks = {r["check"]: r["status"] for r in self_review(metrics(b, {}, None)[0])}
            self.assertEqual(checks["Height and access after assembly"], "NOT VERIFIED")

    def test_i2c_rejects_window_without_e24_value(self):
        import contextlib
        import io
        from pcb_calc import main

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["i2c", "--cbus", "361"]), 1)
        self.assertNotIn("Recommended", output.getvalue())

    def label_only(s, b, cfg=None):
        before = copy(b)
        label(b, cfg, verbose=False)
        return diff(before, b)

    def test_T13_label_mode_moves_no_part(s):
        b = board([(f"R{i}", R06, 6 + 2.0 * i, 10 + (i % 2), 0, "F") for i in range(8)] + [("U1", SO8, 20, 24, 0, "F")])
        d = s.label_only(b)
        s.assertEqual(enforce(d, "label"), [], d)
        s.assertNotIn("placement", d)

    def test_T14_label_mode_rejects_a_side_change(s):
        b = board([("R1", R06, 10, 10, 0, "F"), ("R2", R06, 14, 10, 0, "F")]); c = copy(b)
        f = c.FindFootprintByReference("R2"); f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        d = diff(b, c)
        s.assertIn("placement", enforce(d, "label"))
        s.assertTrue(any("side change R2" == v for v in enforce(d, "placement")))
        s.assertEqual(enforce(d, "placement", allow_side=True), [])

    def test_T15_no_netlist_change_and_a_change_is_seen(s):
        parts, sig = pullups(5, 8, 12, 1.8)
        b = board(parts + [("J1", HDR, 30, 30, 0, "F")]); nets(b, sig)
        c = copy(b)
        refine(c, classify(c), verbose=False); label(c, verbose=False)
        d = diff(b, c)
        s.assertFalse(any(k in d for k in ("nets", "netlist", "footprint", "value", "outline", "routing", "zones")), d)
        nets(c, [("R1", "2", "OTHER")])
        s.assertIn("nets", diff(b, c))

    def test_T16_T22_good_and_sparse_board_stays(s):
        parts = [(f"R{i}", R06, 6 + 5.0 * (i % 5), 8 + 6.0 * (i // 5), 0, "F") for i in range(10)]
        b = board(parts); nets(b, [(f"R{i}", "1", "+3V3") for i in range(10)] + [(f"R{i}", "2", f"S{i}") for i in range(10)])
        p0 = pos(b)
        s.assertEqual(refine(b, classify(b), verbose=False), [])
        s.assertEqual(pos(b), p0)

    def test_T17_bottom_labels_mirrored_and_readable(s):
        b = board([(f"R{i}", R06, 6 + 2.2 * i, 14, 90, "B") for i in range(6)])
        label(b, verbose=False)
        for f in b.GetFootprints():
            t = f.Reference()
            s.assertTrue(t.IsMirrored()); s.assertIn(round(t.GetTextAngleDegrees()) % 360, (0, vertical(True)))
        s.assertEqual(measure(b)["turned"], [])

    def test_T18_pin_label_sits_at_its_pad(s):
        b = board([("J1", HDR, 15, 10, 90, "F")], nets=[("J1", str(p), f"SIG{p}") for p in range(1, 5)])
        cfg = dict(functions=[dict(set="J1", ref="J1", pad=str(p), text=f"S{p}", net=f"^SIG{p}$", side="top", source="netlist") for p in range(1, 5)])
        label(b, cfg, verbose=False)
        s.assertEqual(measure(b, cfg)["pin_label"], [])
        from silk_refdes import function_texts
        T = {t.GetText(): t for t in function_texts(b)}
        a, c = T["S1"].GetPosition(), T["S4"].GetPosition()
        T["S1"].SetPosition(c); T["S4"].SetPosition(a)                      # swap two pin names
        s.assertTrue(measure(b, cfg)["pin_label"])

    def test_T19_no_invented_function_label(s):
        b = board([("J1", HDR, 15, 10, 90, "F")], nets=[("J1", "1", "A"), ("J1", "2", "B")])
        cfg = dict(functions=[dict(ref="J1", pad="1", text="24V", net="^24V$", source="guess"), dict(ref="J1", text="RS485")])
        rep = label(b, cfg, verbose=False)
        from silk_refdes import function_texts
        s.assertEqual(function_texts(b), []); s.assertEqual(len(rep["refused"]), 2)

    def test_T20_second_run_changes_nothing(s):
        parts, sig = pullups(6, 6, 12, 1.75)
        b = board(parts + [("U1", SO8, 25, 25, 0, "F"), ("C1", C08, 25, 30, 0, "F")]); nets(b, sig)
        cls = classify(b)
        refine(b, cls, verbose=False); label(b, verbose=False)
        c = copy(b)
        s.assertEqual(refine(c, classify(c), verbose=False), [])
        s.assertEqual(label(c, verbose=False)["moved"], 0)
        s.assertEqual(diff(b, c), {})


class Placement(unittest.TestCase):
    def dense(s):
        """Two staggered resistors pressed together with free room around them, signals to a header."""
        parts = [("R1", R06, 12, 12, 0, "F"), ("R2", R06, 12, 13.55, 0, "F"), ("R3", R06, 20, 12, 90, "F"), ("J1", HDR, 30, 12, 0, "F")]
        b = board(parts)
        nets(b, [("R1", "1", "+3V3"), ("R1", "2", "A"), ("J1", "1", "A"), ("R2", "1", "+3V3"), ("R2", "2", "B"), ("J1", "2", "B"), ("R3", "1", "+3V3"), ("R3", "2", "C"), ("J1", "3", "C")])
        return b

    def test_T21_T25_dense_pair_gets_air_without_global_loss(s):
        b = s.dense()
        B0 = Board(b, classify(b), PR, {})
        g0 = B0.gaps(B0.ix["R1"], np.array([B0.xy[B0.ix["R1"], 0]]), np.array([B0.xy[B0.ix["R1"], 1]]))[0][0]
        a0 = analyse(copy(b))
        log = refine(b, classify(b), verbose=False)
        s.assertTrue(log, "dense pair not handled")
        B1 = Board(b, classify(b), PR, {})
        g1 = B1.gaps(B1.ix["R1"], np.array([B1.xy[B1.ix["R1"], 0]]), np.array([B1.xy[B1.ix["R1"], 1]]))[0][0]
        s.assertGreaterEqual(g1, g0 + PR["min_fix"] - 1e-9)
        a1 = analyse(copy(b))
        for side in ("top", "bottom"):
            s.assertLessEqual(a1[side]["scales"][10.0]["pinch"]["max"], a0[side]["scales"][10.0]["pinch"]["max"] + 1e-6)
        for m in log:
            s.assertTrue(m["trigger"]); s.assertEqual(m["rotation"], "unchanged"); s.assertLessEqual(m["wire_change_mm"], PR["total_slack"] + 1e-6)

    def test_T24_critical_parts_stay(s):
        b = board([("U1", SO8, 15, 15, 0, "F"), ("C1", C08, 15, 19.0, 0, "F"), ("Y1", XT, 24, 15, 0, "F"), ("C2", C08, 24, 18.2, 0, "F")])
        nets(b, [("U1", "8", "+3V3"), ("U1", "4", "GND"), ("C1", "1", "+3V3"), ("C1", "2", "GND"), ("Y1", "1", "XIN"), ("C2", "1", "XIN"), ("C2", "2", "GND"), ("Y1", "2", "GND")])
        c = classify(b)
        s.assertEqual((c["C1"]["mobility"], c["Y1"]["mobility"], c["C2"]["mobility"]), ("CRITICAL", "CRITICAL", "CRITICAL"), c)
        p0 = pos(b)
        refine(b, c, verbose=False)
        for r in ("C1", "Y1", "C2", "U1"):
            s.assertEqual(pos(b)[r], p0[r])

    def test_T28_keepout_and_isolation_band_hold(s):
        b = s.dense()
        K = [[8, 8, 16, 11.4], [8, 14.0, 16, 18]]                          # both touch the pair already
        cfg = dict(keepouts=[dict(side="F", rect=k, reason="test") for k in K])
        def area():
            out = []
            for r in ("R1", "R2"):
                q = b.FindFootprintByReference(r).GetCourtyard(pcbnew.F_CrtYd).BBox()
                l, t, r_, b_ = mm(q.GetLeft()), mm(q.GetTop()), mm(q.GetRight()), mm(q.GetBottom())
                out += [max(0, min(r_, k[2]) - max(l, k[0])) * max(0, min(b_, k[3]) - max(t, k[1])) for k in K]
            return out
        a0 = area()
        refine(b, classify(b), cfg, verbose=False)
        for x, y in zip(area(), a0):
            s.assertLessEqual(x, y + 1e-9)                                  # an old intrusion may shrink, never grow

    def test_T29_edge_limit_holds(s):
        b = board([("R1", R06, 4.0, 10, 0, "F"), ("R2", R06, 4.0, 11.5, 0, "F")], 30, 30)
        nets(b, [("R1", "1", "+3V3"), ("R2", "1", "+3V3"), ("R1", "2", "A"), ("R2", "2", "B")])
        left = lambda: {f.GetReference(): mm(f.GetCourtyard(pcbnew.F_CrtYd).BBox().GetLeft()) for f in b.GetFootprints()}
        l0 = left()
        refine(b, classify(b), verbose=False)
        for r, v in left().items():
            s.assertGreaterEqual(v, min(PR["edge"], l0[r]) - 1e-6)
        label(b, verbose=False)
        e = b.GetBoardEdgesBoundingBox()
        from silk_refdes import ink
        for f in b.GetFootprints():
            q = ink(f.Reference())
            s.assertGreaterEqual(q[0], mm(e.GetLeft()) + SR["edge"] - 1e-6)

    def test_T34_wire_gain_alone_moves_nothing(s):
        b = board([("R1", R06, 10, 10, 0, "F"), ("J1", HDR, 30, 10, 0, "F")])
        nets(b, [("R1", "1", "+3V3"), ("R1", "2", "A"), ("J1", "1", "A")])
        s.assertEqual(refine(b, classify(b), verbose=False), [])           # 20 mm of wire to gain, no problem to fix

    def test_T35_no_oscillation(s):
        b = s.dense()
        log = refine(b, classify(b), dict(placement=dict(rounds=10)), verbose=False)
        seen = {}
        for m in log:
            seen.setdefault(m["ref"], [m["before"]])
            s.assertNotIn(tuple(m["after"]), [tuple(v) for v in seen[m["ref"]]])
            seen[m["ref"]].append(m["after"])
        for r, v in seen.items():
            s.assertLessEqual(len(v) - 1, PR["max_moves"])

    def test_T39_rows_move_as_rows(s):
        parts, sig = pullups(5, 8, 12, 1.65)
        b = board(parts + [("J1", HDR, 30, 25, 0, "F")]); nets(b, sig)
        refine(b, classify(b), verbose=False)
        ys = {round(mm(b.FindFootprintByReference(f"R{i}").GetPosition().y), 4) for i in range(1, 6)}
        xs = sorted(mm(b.FindFootprintByReference(f"R{i}").GetPosition().x) for i in range(1, 6))
        s.assertEqual(len(ys), 1)
        s.assertLess(np.ptp(np.diff(xs)), 1e-6)                             # one pitch

    def test_T41_touching_parts_never_overlap(s):
        """A part that only touches a neighbour (gap 0) is crowded, so it is a trigger; a move into the neighbour is not a fix."""
        b = board([("R1", R06, 12, 12, 0, "F"), ("R2", R06, 12, 12, 0, "F"), ("R3", R06, 20, 12, 90, "F"), ("J1", HDR, 30, 12, 0, "F")])
        r1, r2 = (b.FindFootprintByReference(r) for r in ("R1", "R2"))
        h = mm(r1.GetCourtyard(pcbnew.F_CrtYd).BBox().GetHeight())
        r2.SetPosition(pcbnew.VECTOR2I(r2.GetPosition().x, r1.GetPosition().y + pcbnew.FromMM(h)))     # exactly touching
        def overlaps():
            Q = [f.GetCourtyard(pcbnew.F_CrtYd).BBox() for f in b.GetFootprints()]
            return [(i, j) for i in range(len(Q)) for j in range(i + 1, len(Q)) if Q[i].Intersects(Q[j]) and
                    min(Q[i].GetRight(), Q[j].GetRight()) - max(Q[i].GetLeft(), Q[j].GetLeft()) > 0 and
                    min(Q[i].GetBottom(), Q[j].GetBottom()) - max(Q[i].GetTop(), Q[j].GetTop()) > 0]
        s.assertEqual(overlaps(), [])
        from placement_refine import Board
        R = dict(PR); R["weights"] = dict(PR["weights"])
        B = Board(b, classify(b), R, {})
        i = B.ix["R2"]
        x, y = B.xy[i]
        ok = B.legal(i, np.array([x, x, x]), np.array([y - .5, y, y + .5]))
        s.assertEqual(list(map(bool, ok)), [False, True, True])                # into R1: never; stay or away: fine
        refine(b, classify(b), verbose=False)
        s.assertEqual(overlaps(), [])

    def test_T42_pad_copper_never_enters_isolation_band(s):
        """Rule area forbidding tracks 0.2 mm left of R2's pad edge; R2 is crowded from the right. The pad centre test
        alone allowed a 0.25 mm step into the band."""
        b = board([("R1", R06, 12, 12, 0, "F"), ("R2", R06, 12, 12, 0, "F"), ("J1", HDR, 30, 12, 0, "F")])
        r1, r2 = (b.FindFootprintByReference(r) for r in ("R1", "R2"))
        w = mm(r1.GetCourtyard(pcbnew.F_CrtYd).BBox().GetWidth())
        r1.SetPosition(pcbnew.VECTOR2I(r2.GetPosition().x + pcbnew.FromMM(w), r2.GetPosition().y))    # R1 touches R2 on the right
        edge = min(mm(p.GetBoundingBox().GetLeft()) for p in r2.Pads())
        z = pcbnew.ZONE(b); z.SetIsRuleArea(True); z.SetDoNotAllowTracks(True); z.SetLayer(pcbnew.F_Cu)
        o = z.Outline(); o.NewOutline()
        for x, y in ((edge - 2.7, 2), (edge - .2, 2), (edge - .2, 22), (edge - 2.7, 22)):
            o.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
        b.Add(z)
        from placement_refine import Board
        B = Board(b, classify(b), dict(PR, weights=dict(PR["weights"])), {})
        i = B.ix["R2"]; x, y = B.xy[i]
        s.assertEqual(list(map(bool, B.legal(i, np.array([x - .25, x - .1]), np.array([y, y])))), [False, True])
        refine(b, classify(b), verbose=False)
        s.assertGreaterEqual(min(mm(p.GetBoundingBox().GetLeft()) for p in r2.Pads()), edge - .2 - 1e-6)

    def test_T43_bidirectional_tvs_needs_no_polarity_mark(s):
        from layout import polarity
        b = pcbnew.BOARD()
        for ref, val in (("D1", "SMBJ33CA"), ("D2", "SMBJ33A"), ("D3", "1N4148W")):
            f = pcbnew.FOOTPRINT(b); f.SetReference(ref); f.SetValue(val); b.Add(f)
        s.assertEqual(polarity(b), ["D2", "D3"])

    def test_T44_project_models_resolve_from_the_project_folder(s):
        """Versions are written to another folder; ${KIPRJMOD} must still mean the project folder (seen: 6 false 'no model')."""
        import tempfile, os
        from placement_audit import models
        d = tempfile.mkdtemp(); os.makedirs(f"{d}/prj/3dmodels"); Path(f"{d}/prj/3dmodels/x.step").write_text("x")
        b = board([("R1", R06, 10, 10, 0, "F")])
        f = b.FindFootprintByReference("R1")
        m = pcbnew.FP_3DMODEL(); m.m_Filename = "${KIPRJMOD}/3dmodels/x.step"; f.Models().clear(); f.Models().push_back(m)
        pcbnew.SaveBoard(f"{d}/copy.kicad_pcb", b); c = pcbnew.LoadBoard(f"{d}/copy.kicad_pcb")
        old = os.environ.pop("KIPRJMOD", None)
        try:
            s.assertEqual(models(c), ["R1"])                                  # copy folder: really missing there
            os.environ["KIPRJMOD"] = f"{d}/prj"
            s.assertEqual(models(c), [])
        finally:
            os.environ.pop("KIPRJMOD", None)
            if old: os.environ["KIPRJMOD"] = old


class Labels(unittest.TestCase):
    def test_T23_T33_rows_and_blocks_share_pattern_and_angle(s):
        b = board([(f"R{i}", R06, 6 + 4.0 * i, 10, 0, "B") for i in range(1, 8)] + [(f"R{10 + i}", R06, 6 + 4.0 * i, 17, 0, "B") for i in range(1, 8)])
        label(b, verbose=False)
        m = measure(b)
        s.assertTrue(m["ok"], m); s.assertEqual(m["off_pattern"], []); s.assertEqual(m["block_mixed"], [])

    def test_T26_font_floor_kept(s):
        b = board([(f"R{10 * y + x}", R06, 4 + 3.0 * x, 4 + 1.6 * y, 0, "F") for x in range(4) for y in range(4)], 18, 12)
        label(b, verbose=False)
        for f in b.GetFootprints():
            s.assertGreaterEqual(mm(f.Reference().GetTextHeight()), SR["floor"][0] - 1e-6)

    def test_T27_label_inside_another_row_is_caught_and_fixed(s):
        b = board([("R1", R06, 10, 10, 0, "F"), ("R2", R06, 10, 14, 0, "F"), ("R3", R06, 10, 18, 0, "F"), ("D1", "Diode_SMD:D_SOD-123", 15, 12, 90, "F")])
        for r, y in (("R1", 8.9), ("R2", 12.9), ("R3", 16.9)):
            put(b, r, 10, y)
        put(b, "D1", 10.3, 10.9)                                           # in the column of R labels
        s.assertTrue(measure(b)["intruder"])
        label(b, verbose=False)
        s.assertEqual(measure(b)["intruder"], [])

    def test_T30_best_valid_kept(s):
        from layout import run
        parts = [(f"R{i}", R06, 6 + 5.0 * (i % 4), 8 + 6.0 * (i // 4), 0, "F") for i in range(8)]
        b = board(parts); nets(b, [(f"R{i}", "1", "+3V3") for i in range(8)] + [(f"R{i}", "2", f"S{i}") for i in range(8)])
        d = tempfile.mkdtemp()
        p = os.path.join(d, "in.kicad_pcb"); pcbnew.SaveBoard(p, b, True)
        rep = run(p, "full", os.path.join(d, "out"))
        s.assertTrue(rep["result"].startswith("B"), rep["result"])         # nothing to gain from placement: no physical change
        s.assertEqual(rep["versions"]["B"]["second_run"], 0)

    def test_T31_missing_model_not_verified(s):
        b = board([("U1", SO8, 20, 20, 0, "F")])
        b.FindFootprintByReference("U1").Models().clear()
        s.assertIn("U1", models(copy(b)))

    def test_T32_no_netlist_is_conservative(s):
        b = board([("R1", R06, 10, 10, 0, "F"), ("C1", C08, 10, 11.6, 0, "F")])
        c = classify(b)
        s.assertEqual((c["R1"]["mobility"], c["C1"]["mobility"]), ("RESTRICTED", "RESTRICTED"))
        s.assertFalse(c["R1"]["certain"])
        for m in refine(b, c, verbose=False):
            s.assertLessEqual(m["distance"], PR["reach"]["RESTRICTED"] + 1e-6)


class Audit(unittest.TestCase):
    def test_T36_parts_without_path_keep_identity(s):
        b = board([("FID1", "Fiducial:Fiducial_1mm_Mask2mm", 5, 5, 0, "F"), ("FID2", "Fiducial:Fiducial_1mm_Mask2mm", 30, 30, 0, "F")])
        s.assertEqual(diff(b, copy(b)), {})

    def test_T37_classification_not_fooled_by_names(s):
        b = board([("D1", "Diode_SMD:D_SOD-123", 10, 10, 0, "F"), ("R1", R06, 15, 10, 0, "F")])
        nets(b, [("D1", "1", "/ui/DIP1_SW"), ("D1", "2", "LED_A"), ("R1", "1", "+3V3"), ("R1", "2", "/ui/DIP1_SW")])
        c = classify(b)
        s.assertNotEqual(c["D1"]["role"], "switch-node diode")
        s.assertEqual(c["R1"]["mobility"], "FLEXIBLE")

    def test_T38_placement_mode_flags_side_change_by_default(s):
        b = board([("R1", R06, 10, 10, 0, "F")]); c = copy(b)
        f = c.FindFootprintByReference("R1"); f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        s.assertTrue(enforce(diff(b, c), "placement"))

    def test_T40_one_big_part_is_not_crowding(s):
        b = board([("J1", "Connector_PinHeader_2.54mm:PinHeader_2x10_P2.54mm_Vertical", 15, 15, 0, "F")], 30, 40)
        d = analyse(b)
        s.assertEqual(d["top"]["scales"][10.0]["pinch"]["max"], 0.0)


if __name__ == "__main__":
    unittest.main()
