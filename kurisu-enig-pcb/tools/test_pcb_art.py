"""Unit tests for pcb_art DFM auditing, nfc_coil inductance/geometry, and code128 barcodes."""
import unittest
import numpy as np

from pcb_art import audit, dfm_board_audit, transfer
from nfc_coil import CoilSpec, estimate_inductance_uH, generate_spiral_segments
from code128 import encode_code128, codes_to_modules, decode_modules, render_vertical_barcode


class TestPcbArtDfm(unittest.TestCase):
    def test_dfm_passes_clean_board(self):
        # 200x400 px -> 10x20 mm (0.05 mm/px)
        board = np.ones((400, 200), dtype=bool)
        f_cu = np.zeros((400, 200), dtype=bool)
        f_open = np.zeros((400, 200), dtype=bool)
        f_silk = np.zeros((400, 200), dtype=bool)
        b_cu = np.zeros((400, 200), dtype=bool)
        b_open = np.zeros((400, 200), dtype=bool)
        b_silk = np.zeros((400, 200), dtype=bool)

        # Safe gold rectangle well inside board (>= 1 mm from edge), ~10% area
        f_cu[40:140, 40:120] = True
        f_open[40:140, 40:120] = True
        b_cu[40:140, 40:120] = True
        b_open[40:140, 40:120] = True
        # Safe silk block well separated from opening (> 0.5 mm)
        f_silk[200:240, 60:140] = True

        rep = dfm_board_audit(f_cu, f_open, f_silk, b_cu, b_open, b_silk, board, 10.0, 20.0)
        self.assertTrue(rep["jlc_free_enig_20pct_pass"])
        self.assertEqual(rep["warnings"], [])
        self.assertEqual(rep["front"]["silk_within_clearance_of_opening_px"], 0)
        self.assertGreaterEqual(rep["front"]["min_copper_edge_clearance_mm"], 1.5)

    def test_dfm_flags_gold_over_20pct_and_silk_near_opening(self):
        board = np.ones((400, 200), dtype=bool)
        f_cu = np.zeros((400, 200), dtype=bool)
        f_open = np.zeros((400, 200), dtype=bool)
        f_silk = np.zeros((400, 200), dtype=bool)
        b_cu = np.zeros((400, 200), dtype=bool)
        b_open = np.zeros((400, 200), dtype=bool)
        b_silk = np.zeros((400, 200), dtype=bool)

        # 25% ENIG gold area -> must fail JLC 20% rule
        f_cu[50:250, 50:150] = True
        f_open[50:250, 50:150] = True
        # Silk right next to opening (1 px = 0.05 mm < 0.15 mm)
        f_silk[251:270, 60:140] = True

        rep = dfm_board_audit(f_cu, f_open, f_silk, b_cu, b_open, b_silk, board, 10.0, 20.0)
        self.assertFalse(rep["jlc_free_enig_20pct_pass"])
        self.assertGreater(rep["front"]["silk_within_clearance_of_opening_px"], 0)
        self.assertTrue(any("20.0%" in w for w in rep["warnings"]))

    def test_translucent_window_detection(self):
        board = np.ones((200, 200), dtype=bool)
        zeros = np.zeros((200, 200), dtype=bool)
        f_open = np.zeros((200, 200), dtype=bool)
        b_open = np.zeros((200, 200), dtype=bool)
        f_open[60:100, 60:140] = True
        b_open[60:100, 60:140] = True
        rep = dfm_board_audit(zeros, f_open, zeros, zeros, b_open, zeros, board, 10.0, 10.0)
        # 40x80 px on 200x200 (10x10mm) = 2mm x 4mm = 8.0 mm^2
        self.assertAlmostEqual(rep["translucent_fr4_window_mm2"], 8.0, places=2)


class TestNfcCoil(unittest.TestCase):
    def test_bottom_stealth_coil_resonance_and_geometry(self):
        spec = CoilSpec(x0_mm=2.5, y0_mm=83.3, width_mm=44.8, height_mm=14.0, turns=6.5, trace_w_mm=0.25, trace_s_mm=0.20)
        info = estimate_inductance_uH(spec)
        self.assertGreater(info["inductance_uH"], 2.3)
        self.assertLess(info["inductance_uH"], 2.8)
        self.assertAlmostEqual(info["est_resonance_MHz_without_ctune"], 13.56, delta=0.8)

        segs, outer_end, inner_end = generate_spiral_segments(spec)
        self.assertGreater(len(segs), 20)
        self.assertNotEqual(outer_end, inner_end)


class TestCode128(unittest.TestCase):
    def test_encode_decode_world_line(self):
        for payload in ["1.048596", "EL PSY KONGROO", "004"]:
            codes = encode_code128(payload)
            mods = codes_to_modules(codes)
            self.assertEqual(decode_modules(mods), payload)

    def test_render_vertical_barcode_inverted_and_normal(self):
        for inv in (False, True):
            arr, meta = render_vertical_barcode("1.048596", 120, 1120, invert_bars=inv)
            self.assertEqual(arr.shape, (1120, 120))
            self.assertEqual(meta["verified_decode"], "1.048596")
            self.assertGreaterEqual(meta["module_px"], 9)


class TestBuiltVariants(unittest.TestCase):
    def test_v12_and_v20_artifacts_and_drc(self):
        import json, zipfile
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        for variant, expected_elec in [("v1.2-decorative", False), ("v2.0-nfc-led", True)]:
            vdir = root / "hardware" / variant
            dfm = json.loads((vdir / "dfm-report.json").read_text(encoding="utf8"))
            self.assertTrue(dfm["jlc_free_enig_20pct_pass"])
            self.assertEqual(dfm["front"]["silk_opening_overlap_px"], 0)
            self.assertEqual(dfm["front"]["silk_within_clearance_of_opening_px"], 0)
            self.assertEqual(dfm["back"]["silk_within_clearance_of_opening_px"], 0)
            self.assertGreaterEqual(dfm["back"]["min_copper_edge_clearance_mm"], 0.30)

            ver = json.loads((vdir / "build-verification.json").read_text(encoding="utf8"))
            zpath = root / ver["gerber_zip"]
            self.assertTrue(zpath.is_file())
            with zipfile.ZipFile(zpath) as z:
                self.assertIsNone(z.testzip())
                names = set(z.namelist())
                for req in [
                    "Gerber_TopLayer.GTL", "Gerber_BottomLayer.GBL",
                    "Gerber_TopSolderMaskLayer.GTS", "Gerber_BottomSolderMaskLayer.GBS",
                    "Gerber_TopSilkscreenLayer.GTO", "Gerber_BottomSilkscreenLayer.GBO",
                    "Gerber_BoardOutlineLayer.GKO", "Drill_PTH_Through.DRL",
                ]:
                    self.assertIn(req, names)
                if expected_elec:
                    self.assertIn("Gerber_BottomPasteLayer.GBP", names)

            if expected_elec:
                self.assertTrue(ver["electrical_drc"]["electrical_drc_clean"])
                self.assertEqual(ver["electrical_drc"]["net_to_net_shorts"], [])
                self.assertEqual(ver["electrical_drc"]["net_to_net_lt_0_14mm"], [])
                self.assertAlmostEqual(ver["nfc_coil_spec"]["est_resonance_MHz_without_ctune"], 13.56, delta=0.3)
                self.assertTrue((vdir / "manufacturing" / "BOM_v2.0_nfc_led.csv").is_file())
                self.assertTrue((vdir / "manufacturing" / "CPL_v2.0_nfc_led.csv").is_file())
                self.assertTrue((root / "docs" / "v2.0-nfc-schematic.svg").is_file())


if __name__ == "__main__":
    unittest.main()
