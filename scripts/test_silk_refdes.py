#!/usr/bin/env python3
"""Regression tests for silk_refdes.py and placement_audit.py on small synthetic boards (no project data).   python3 test_silk_refdes.py
Add a case here for every review finding that the tools missed."""
import os, tempfile, unittest
import pcbnew
from placement_audit import audit, compare
from silk_refdes import body, claim, ink, label, load_functions, measure, mm, nm, screw, vertical

LIB = os.environ.get("KICAD10_FOOTPRINT_DIR", "/usr/share/kicad/footprints")
R06, C08 = "Resistor_SMD:R_0603_1608Metric", "Capacitor_SMD:C_0805_2012Metric"
SO8, M3, HDR = "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "MountingHole:MountingHole_3.2mm_M3", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical"


def board(parts, w=40, h=40, nets=()):
    b = pcbnew.BOARD()
    e = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECT)
    e.SetStart(pcbnew.VECTOR2I(0, 0)); e.SetEnd(pcbnew.VECTOR2I(nm(w), nm(h))); e.SetLayer(pcbnew.Edge_Cuts); e.SetWidth(nm(.1)); b.Add(e)
    for ref, fp, x, y, rot, side in parts:
        lib, name = fp.split(":")
        f = pcbnew.FootprintLoad(f"{LIB}/{lib}.pretty", name)
        f.SetFPID(pcbnew.LIB_ID(lib, name)); f.SetReference(ref); b.Add(f)
        p = pcbnew.VECTOR2I(nm(x), nm(y)); f.SetPosition(p)
        if side == "B":
            f.Flip(p, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        f.SetOrientationDegrees(rot); f.Value().SetVisible(False)
        for g in list(f.GraphicalItems()):
            if isinstance(g, pcbnew.PCB_TEXT) and g.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                f.Delete(g)
    for ref, pad, net in nets:
        n = b.FindNet(net)
        if not n:
            n = pcbnew.NETINFO_ITEM(b, net); b.Add(n)
        next(p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == pad).SetNet(n)
    return b


def copy(b):
    p = tempfile.mktemp(suffix=".kicad_pcb"); pcbnew.SaveBoard(p, b, True)
    c = pcbnew.LoadBoard(p); os.unlink(p)
    return c


def put(b, ref, x, y, ang=0):
    t = b.FindFootprintByReference(ref).Reference()
    t.SetTextSize(pcbnew.VECTOR2I(nm(.72), nm(.8))); t.SetTextThickness(nm(.15)); t.SetTextAngleDegrees(ang); t.SetPosition(pcbnew.VECTOR2I(nm(x), nm(y)))


def fix(s, b, cfg=None):
    before = copy(b)
    rep = label(b, cfg, verbose=False)
    m, c = measure(b, cfg), compare(before, b)
    s.assertFalse(c["moved"] or c["turned"] or c["other_side"] or c["nets"] or c["footprint"] or c["outline"] or c["copper"], c)
    return rep, m


class Silk(unittest.TestCase):
    def test_only_explicitly_located_refdes_may_be_hidden(self):
        b = board([("R1", R06, 10, 10, 0, "F"), ("R2", R06, 18, 18, 0, "F")])
        cfg = {"silkscreen": {"assembly_drawing": "assembly-top.pdf", "omit_refdes": {"R1": "A2"}}}
        label(b, cfg, verbose=False)
        self.assertFalse(b.FindFootprintByReference("R1").Reference().IsVisible())
        self.assertTrue(b.FindFootprintByReference("R2").Reference().IsVisible())
        self.assertEqual(measure(b, cfg)["hidden"], [])
        self.assertEqual(measure(b)["hidden"], ["R1"])
        with self.assertRaisesRegex(ValueError, "assembly_drawing"):
            label(b, {"silkscreen": {"omit_refdes": {"R1": "A2"}}}, verbose=False)

    def test_missing_configured_function_label_fails_measurement(self):
        b = board([("J1", HDR, 20, 20, 0, "F")])
        cfg = {"functions": [{"ref": "J1", "text": "INPUT", "source": "requirements"}]}
        report = measure(b, cfg)
        self.assertFalse(report["ok"])
        self.assertEqual(report["missing_functions"], ["J1 'INPUT' (top)"])

    def test_existing_function_text_near_wrong_component_fails_measurement(self):
        from silk_refdes import function_texts

        b = board([("J1", HDR, 10, 10, 0, "F"), ("J2", HDR, 30, 20, 0, "F")])
        cfg = {"functions": [{"ref": "J1", "text": "INPUT", "source": "requirements"}]}
        label(b, cfg, verbose=False)
        self.assertTrue(measure(b, cfg)["ok"])
        text = function_texts(b)[0]
        text.SetPosition(pcbnew.VECTOR2I(nm(33), nm(24)))
        report = measure(b, cfg)
        self.assertFalse(report["ok"])
        self.assertEqual(report["missing_functions"], ["J1 'INPUT' (top)"])

    def test_two_codes_read_as_one(s):
        b = board([("R1", R06, 10, 10, 0, "F"), ("C2", R06, 13, 10, 0, "F")])
        put(b, "R1", 10.5, 8.8); put(b, "C2", 12.3, 8.8)
        s.assertTrue(measure(b)["merged"])
        s.assertTrue(fix(s, b)[1]["ok"])

    def test_hole_label_beside_a_capacitor(s):
        b = board([("H7", M3, 12, 12, 0, "F"), ("C9", R06, 18, 12, 0, "F")])
        put(b, "H7", 14, 12)
        s.assertTrue(measure(b)["touch"])                    # under the washer
        s.assertTrue(fix(s, b)[1]["ok"])

    def test_screw_is_found_by_geometry(s):
        b = board([("MH1", M3, 12, 12, 0, "F"), ("J1", HDR, 25, 12, 0, "F")])
        s.assertEqual({f.GetReference(): bool(screw(f)) for f in b.GetFootprints()}, {"MH1": True, "J1": False})

    def test_owner_is_the_part_it_sits_beside(s):
        b = board([("U1", SO8, 12, 10, 0, "F"), ("R5", R06, 12, 15, 90, "F")])
        put(b, "U1", 11.0, 15.0, 90)                         # touches nothing, centred on R5
        put(b, "R5", 13.5, 15.0, 90)
        s.assertTrue(measure(b)["ambiguous"])
        s.assertTrue(fix(s, b)[1]["ok"])

    def test_row_has_one_pattern(s):
        b = board([(f"R{i}", R06, 6 + 4.5 * i, 20, 0, "B") for i in range(1, 7)] + [("C1", R06, 6 + 4.5 * 6, 22.0, 0, "B")])
        rep, m = fix(s, b)
        s.assertTrue(m["ok"]); s.assertEqual(m["off_pattern"], [])

    def test_bottom_reads_from_the_bottom(s):
        b = board([(f"R{i}", R06, 8 + 1.7 * i, 20, 90, "B") for i in range(1, 9)])
        rep, m = fix(s, b)
        s.assertTrue(m["ok"], m)
        for f in b.GetFootprints():
            s.assertTrue(f.Reference().IsMirrored()); s.assertIn(round(f.Reference().GetTextAngleDegrees()) % 360, (0, vertical(True)))
        b.FindFootprintByReference("R1").Reference().SetTextAngleDegrees(90)
        s.assertIn("R1", measure(b)["turned"])

    def test_pin_label_follows_the_pad_not_the_position(s):
        cfg = dict(functions=[dict(set=j, ref=j, pad=str(p), text=f"S{p}", net=f"^SIG{p}$", side="bottom", source="netlist") for j in ("J1", "J2") for p in range(1, 5)])
        b = board([("J1", HDR, 10, 10, 90, "F"), ("J2", HDR, 25, 25, 270, "F")], nets=[(j, str(p), f"SIG{p}") for j in ("J1", "J2") for p in range(1, 5)])
        rep, m = fix(s, b, cfg)
        s.assertEqual((m["functions"], rep["dropped"], m["ok"]), (8, [], True), (rep, m))
        P = [(p, body(f)) for f in b.GetFootprints() for p in f.Pads()]
        from silk_refdes import function_texts, box
        for t in function_texts(b):
            p = min(P, key=lambda q: claim(ink(t), box(q[0].GetBoundingBox())))[0]
            s.assertEqual(p.GetNetname(), "SIG" + t.GetText()[1:])

    def test_unknown_function_is_not_printed(s):
        b = board([("J1", HDR, 10, 10, 90, "F")], nets=[("J1", "1", "A"), ("J1", "2", "B")])
        for bad in (dict(ref="J1", text="24V"), dict(ref="J1", pad="1", text="B", net="^B$", source="x"), dict(ref="J1", pad="9", text="B", net="B", source="x"), dict(ref="J1", pad="1", text="A", source="x")):
            good, refused = load_functions(b, dict(functions=[bad]))
            s.assertEqual((good, len(refused)), ([], 1))
        two = [dict(set="q", ref="J1", pad="1", text="A", net="^A$", source="x"), dict(set="q", ref="J1", pad="2", text="Z", net="^Z$", source="x")]
        s.assertEqual(load_functions(b, dict(functions=two))[0], [])      # half a connector is not labelled

    def test_no_room_is_reported_not_hidden(s):
        b = board([(f"R{10 * y + x}", R06, 4 + 3.0 * x, 4 + 1.5 * y, 0, "F") for x in range(9) for y in range(9)], 32, 20)
        rep, m = fix(s, b)
        s.assertFalse(m["ok"]); s.assertEqual(m["hidden"], []); s.assertEqual(m["small"], [])

    def test_second_run_changes_nothing(s):
        b = board([(f"R{i}", R06, 5 + 3.4 * (i % 8), 10 + 3 * (i // 8), 90 * (i % 2), "FB"[i % 3 == 0]) for i in range(24)] + [("U1", SO8, 20, 28, 0, "F")])
        fix(s, b)
        c = copy(b)
        s.assertEqual(label(c, verbose=False)["moved"], 0)
        s.assertEqual(compare(b, c)["labels_changed"], [])

    def test_missing_model_is_unverified(s):
        b = board([("R1", R06, 10, 10, 0, "F"), ("U1", SO8, 20, 20, 0, "F")])
        b.FindFootprintByReference("U1").Models().clear()
        s.assertIn("U1", audit(copy(b), 10)["height_unverified"])

    def test_compare_sees_a_moved_part(s):
        b = board([("R1", R06, 10, 10, 0, "F")]); c = copy(b)
        c.FindFootprintByReference("R1").Move(pcbnew.VECTOR2I(nm(.1), 0))
        s.assertEqual(compare(b, c)["moved"], [("R1", .1)])


if __name__ == "__main__":
    unittest.main()
