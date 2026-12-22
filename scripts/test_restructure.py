#!/usr/bin/env python3
"""Regression tests for rebalance.py (side balancing) and grow.py (board growth), synthetic boards only.
   python3 test_restructure.py [-k T45]"""
import unittest
import numpy as np
import pcbnew
from test_silk_refdes import board, R06, C08, SO8, HDR
from test_layout import nets, pullups
from silk_refdes import mm, nm
from classify import classify
from rebalance import rebalance, height
from grow import grow


class Outline(unittest.TestCase):
    def test_grow_scales_circular_outline(self):
        b = board([("R1", R06, 10, 10, 0, "F")])
        for drawing in list(b.GetDrawings()):
            b.Remove(drawing)
        circle = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_CIRCLE)
        circle.SetLayer(pcbnew.Edge_Cuts)
        circle.SetCenter(pcbnew.VECTOR2I(nm(20), nm(20)))
        circle.SetEnd(pcbnew.VECTOR2I(nm(40), nm(20)))
        circle.SetWidth(nm(.1))
        b.Add(circle)
        with self.assertRaisesRegex(ValueError, "uniform"):
            grow(b, (1.1, 1.2), verbose=False)
        self.assertAlmostEqual(mm(circle.GetRadius()), 20)
        grow(b, 1.2, verbose=False)
        self.assertAlmostEqual(mm(circle.GetRadius()), 24)
        width = mm(b.GetBoardEdgesBoundingBox().GetWidth())
        self.assertAlmostEqual(b._grow["outline_after"][0], width, places=2)

LED = "LED_SMD:LED_0603_1608Metric"


def cy(f):
    q = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd).BBox()
    return np.array([mm(q.GetLeft()), mm(q.GetTop()), mm(q.GetRight()), mm(q.GetBottom())])


def crowded():
    parts, sig = pullups(6, 10, 15, 1.65)
    b = board(parts + [("J1", HDR, 30, 30, 0, "F")]); nets(b, sig + [("J1", str(k + 1), f"S{k + 1}") for k in range(4)])
    return b


FORCE = dict(rebalance=dict(target=0.0))          # tiny test boards are never crowded by area: force the balance


class Rebalance(unittest.TestCase):
    def test_T45_small_parts_leave_the_crowded_side_legally(s):
        b = crowded()
        log = rebalance(b, cfg=FORCE, verbose=False)
        s.assertTrue(log)
        moved = {m["ref"] for m in log}
        B = [f for f in b.GetFootprints() if f.IsFlipped()]
        s.assertEqual({f.GetReference() for f in B}, moved)
        for m in log:
            s.assertEqual(m["side"], ["F", "B"]); s.assertTrue(m["trigger"]); s.assertIn("checks", m)
        Q = [cy(f) for f in B]
        for i in range(len(Q)):                                          # gap >= 0.25 mm on the new side, no overlap
            for j in range(i):
                gx = max(Q[i][0] - Q[j][2], Q[j][0] - Q[i][2]); gy = max(Q[i][1] - Q[j][3], Q[j][1] - Q[i][3])
                s.assertGreaterEqual(max(gx, gy), .25 - 1e-6)

    def test_T46_height_limit_keeps_parts(s):
        b = crowded()
        s.assertEqual(rebalance(b, cfg=dict(rebalance=dict(target=0.0, max_height=dict(B=.3))), verbose=False), [])
        s.assertIsNone(height("Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"))     # unknown height: never a candidate

    def test_T47_leds_never_change_side(s):
        b = board([(f"D{i}", LED, 10 + 1.7 * i, 15, 0, "F") for i in range(1, 5)] + [("J1", HDR, 30, 30, 0, "F")])
        nets(b, [(f"D{i}", "1", f"S{i}") for i in range(1, 5)] + [(f"D{i}", "2", "+3V3") for i in range(1, 5)] + [("J1", "1", "S1")])
        cls = classify(b)
        for r in cls:
            if r.startswith("D"):
                cls[r] = dict(cls[r], mobility="FLEXIBLE")                 # even if a config made them movable
        log = rebalance(b, cls=cls, cfg=FORCE, verbose=False)
        s.assertEqual([m["ref"] for m in log if m["ref"].startswith("D") and "LED" in m["role"]], [])

    def test_T48_keepout_on_target_side_is_honoured(s):
        b = crowded()
        cfg = dict(FORCE, keepouts=[dict(side="B", rect=[0, 0, 40, 40], reason="test")])
        s.assertEqual(rebalance(b, cfg=cfg, verbose=False), [])

    def test_T49_report_says_when_growth_is_needed(s):
        b = crowded()
        rebalance(b, cfg=dict(rebalance=dict(target=0.001)), verbose=False)
        r = b._rebalance
        s.assertIn("potential_if_all_candidates_moved", r)
        s.assertIn("refused", r)
        s.assertTrue(r["grow_needed"] is None or r["grow_needed"]["scale"] > 1)


class RebalanceLabels(unittest.TestCase):
    def test_T54_no_landing_on_labels_of_the_target_side(s):
        b = crowded()
        t = pcbnew.PCB_TEXT(b); t.SetText("XXXXXXXXXXXXXXXXXXXXXXXXXXXX"); t.SetLayer(pcbnew.B_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(nm(8), nm(8))); t.SetTextThickness(nm(1)); t.SetPosition(pcbnew.VECTOR2I(nm(20), nm(20))); t.SetMirrored(True)
        b.Add(t)
        log = rebalance(b, cfg=FORCE, verbose=False)
        q = t.GetBoundingBox(); ink = [mm(q.GetLeft()), mm(q.GetTop()), mm(q.GetRight()), mm(q.GetBottom())]
        for f in b.GetFootprints():
            if f.IsFlipped():
                c = cy(f)
                gx = max(c[0] - ink[2], ink[0] - c[2]); gy = max(c[1] - ink[3], ink[1] - c[3])
                s.assertGreaterEqual(max(gx, gy), .6 - 1e-6, f.GetReference())
        s.assertIn("labels", b._rebalance["refused"])


class RebalanceProximity(unittest.TestCase):
    def test_T57_flip_keeps_proximity_limit(s):
        b = crowded()
        pd = lambda r, n: np.array([mm(b.FindFootprintByReference(r).FindPadByNumber(n).GetPosition().x), mm(b.FindFootprintByReference(r).FindPadByNumber(n).GetPosition().y)])
        lim = {r: np.abs(pd(r, "2") - pd("J1", "1")).sum() for r in ("R1", "R2", "R3")}
        rebalance(b, cfg=dict(FORCE, proximity=[dict(a=f"{r}.2", b="J1.1", max=0.0) for r in lim]), verbose=False)
        for r, d0 in lim.items():                                       # limit 0 is unreachable: never farther than before
            s.assertLessEqual(np.abs(pd(r, "2") - pd("J1", "1")).sum(), d0 + 1e-3, r)


class Grow(unittest.TestCase):
    def setUp(s):
        s.b = board([("J1", HDR, 3.0, 20, 0, "F"), ("U1", SO8, 20, 20, 0, "F"), ("C1", C08, 20, 24.5, 0, "F"), ("R1", R06, 30, 10, 0, "F")], 40, 40)
        nets(s.b, [("U1", "8", "+3V3"), ("U1", "4", "GND"), ("C1", "1", "+3V3"), ("C1", "2", "GND"), ("J1", "1", "+3V3"), ("J1", "2", "GND"),
                   ("R1", "1", "+3V3"), ("R1", "2", "SIG"), ("U1", "1", "SIG")])

    def test_T50_edge_parts_keep_edge_distance_and_others_scale(s):
        b = s.b
        j0 = cy(b.FindFootprintByReference("J1"))[0]
        r0 = np.array([mm(b.FindFootprintByReference("R1").GetPosition().x), mm(b.FindFootprintByReference("R1").GetPosition().y)])
        grow(b, 1.2, verbose=False)
        e = b.GetBoardEdgesBoundingBox()
        s.assertAlmostEqual(mm(e.GetWidth()), 40 * 1.2 + .1, delta=.02)                  # bounding box includes the 0.1 mm line
        s.assertAlmostEqual(cy(b.FindFootprintByReference("J1"))[0] - mm(e.GetLeft()), j0 + .05, delta=.02)   # same distance to the edge
        r1 = np.array([mm(b.FindFootprintByReference("R1").GetPosition().x), mm(b.FindFootprintByReference("R1").GetPosition().y)])
        np.testing.assert_allclose(r1, 20 + (r0 - 20) * 1.2, atol=1e-3)

    def test_T51_attached_part_keeps_its_offset(s):
        b = s.b
        pos = lambda r: np.array([mm(b.FindFootprintByReference(r).GetPosition().x), mm(b.FindFootprintByReference(r).GetPosition().y)])
        cls = classify(b)
        cls["C1"] = dict(cls["C1"], mobility="CRITICAL")
        o0 = pos("C1") - pos("U1")
        grow(b, 1.3, cls=cls, verbose=False)
        np.testing.assert_allclose(pos("C1") - pos("U1"), o0, atol=1e-4)

    def test_T52_isolation_band_never_narrower(s):
        b = s.b
        z = pcbnew.ZONE(b); z.SetIsRuleArea(True); z.SetDoNotAllowTracks(True); z.SetLayer(pcbnew.F_Cu)
        o = z.Outline(); o.NewOutline()
        for x, y in ((25, 0), (27.5, 0), (27.5, 40), (25, 40)):
            o.Append(nm(x), nm(y))
        b.Add(z)
        grow(b, 1.15, verbose=False)
        q = z.Outline().BBox()
        s.assertGreaterEqual(mm(q.GetWidth()), 2.5 - 1e-6)
        s.assertLessEqual(mm(q.GetWidth()), 2.5 + .05)                   # T55: not wider either (pads straddling it)

    def test_T56_proximity_rule_distance_kept(s):
        b = s.b
        pd = lambda r, n: np.array([mm(b.FindFootprintByReference(r).FindPadByNumber(n).GetPosition().x), mm(b.FindFootprintByReference(r).FindPadByNumber(n).GetPosition().y)])
        d0 = np.abs(pd("R1", "1") - pd("J1", "1")).sum()
        grow(b, 1.4, cfg=dict(proximity=[dict(a="R1.1", b="J1.1", max=d0)]), verbose=False)   # R1 is far from J1: plain scaling would stretch it
        s.assertLessEqual(np.abs(pd("R1", "1") - pd("J1", "1")).sum(), d0 + 1e-3)
        s.assertEqual(b._grow["proximity_over"], [])

    def test_T53_routed_board_is_refused(s):
        b = s.b
        t = pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(nm(5), nm(5))); t.SetEnd(pcbnew.VECTOR2I(nm(9), nm(5))); t.SetLayer(pcbnew.F_Cu); b.Add(t)
        with s.assertRaises(ValueError):
            grow(b, 1.1, verbose=False)


if __name__ == "__main__":
    unittest.main()
