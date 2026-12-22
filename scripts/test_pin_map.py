"""End-to-end checks of the reviewed pin-map CLI."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class PinMapCLI(unittest.TestCase):
    def test_checks_pin_net_and_orderable_part(self):
        with TemporaryDirectory() as directory:
            netlist = Path(directory) / "board.xml"
            netlist.write_text("""<export>
              <components>
                <comp ref="U1"><fields><field name="MPN">LP5907MFX-3.3/NOPB</field></fields></comp>
              </components>
              <nets>
                <net code="1" name="/VIN"><node ref="U1" pin="1"/></net>
                <net code="2" name="+3V3"><node ref="U1" pin="5"/></net>
              </nets>
            </export>""", encoding="utf-8")
            pin_map = Path(directory) / "pin-map.csv"
            command = [sys.executable, str(Path(__file__).with_name("pin_map.py")), str(netlist), str(pin_map)]
            header = "ref,symbol_pin,expected_net,mpn\n"
            for rows, status, detail in (
                ("U1,1,/VIN,LP5907MFX-3.3/NOPB\nU1,5,+3V3,LP5907MFX-3.3/NOPB\n", 0, "2 pin checks passed"),
                ("U1,1,+3V3,LP5907MFX-3.3/NOPB\n", 1, "found '/VIN'"),
                ("U1,1,/VIN,LP5907SNX-3.3/NOPB\n", 1, "found 'LP5907MFX-3.3/NOPB'"),
                ("U1,8,/VIN,LP5907MFX-3.3/NOPB\n", 1, "pin missing"),
                ("", 2, "no pin checks"),
            ):
                with self.subTest(rows=rows):
                    pin_map.write_text(header + rows, encoding="utf-8")
                    result = subprocess.run(command, text=True, capture_output=True, check=False)
                    self.assertEqual(result.returncode, status, result.stderr)
                    self.assertIn(detail, result.stdout + result.stderr)
