import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook

from pumpgen.model import Pump
from pumpgen.workbook import InputError, read_workbook
from pumpgen.autocad import AutoCADError, publish_output, retry_com
from pumpgen.drawing import build_drawing


HEADERS = ["泵的设备位号", "静荷载质量", "螺栓孔个数", "方孔尺寸", "孔深度", "底板宽度",
           "底板孔x方向间距", "底板长度", "泵中心线y方向距底板距离", "底板孔y方向距边缘距离",
           "底板孔y方向间距", "基础顶标高", "动力系数"]
ROW = ["P-001A/B", 2570, 6, 150, 350, 870, 820, 2070, 160, 230, 800, 0.048, 1.8]


class WorkbookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "pump.xlsx"

    def tearDown(self):
        self.temp.cleanup()

    def write(self, rows=None, headers=None):
        w = Workbook()
        w.active.title = "测试"
        w.active.append(headers or HEADERS)
        for r in rows or [ROW]:
            w.active.append(r)
        w.save(self.path)

    def test_legacy_headers_use_kg_m_and_keep_decimals(self):
        r = ROW.copy()
        r[8], r[11] = -80.5, -0.125
        self.write([r])
        data = read_workbook(self.path)
        self.assertEqual(len(data.pumps), 1)
        p = data.pumps[0]
        self.assertEqual((p.mass_kg, p.elevation_m, p.D), (2570, -0.125, -80.5))
        self.assertTrue(data.warnings)

    def test_optional_foundation_margin_column(self):
        self.write([ROW + [150]], HEADERS + ["基础外扩边距(mm)"])
        self.assertEqual(read_workbook(self.path).pumps[0].foundation_margin, 150)
        self.write([ROW + [None]], HEADERS + ["基础外扩边距(mm)"])
        self.assertEqual(read_workbook(self.path).pumps[0].foundation_margin, 100)
        for value in (-1, 0, 'abc', '=100+50'):
            self.write([ROW + [value]], HEADERS + ["基础外扩边距(mm)"])
            with self.assertRaises(InputError):
                read_workbook(self.path)

    def test_explicit_units_convert_and_columns_can_move(self):
        headers = HEADERS.copy()
        headers[1], headers[11] = "静载荷(kN)", "基础顶标高(mm)"
        row = ROW.copy()
        row[1], row[11] = 9.80665, 200
        self.write([list(reversed(row))], list(reversed(headers)))
        p = read_workbook(self.path).pumps[0]
        self.assertAlmostEqual(p.mass_kg, 1000)
        self.assertAlmostEqual(p.elevation_m, .2)

    def test_errors_include_sheet_row_field_and_do_not_drop_bad_rows(self):
        bad = ROW.copy()
        bad[2] = 5
        missing = ROW.copy()
        missing[5] = None
        self.write([ROW, bad, missing])
        with self.assertRaises(InputError) as cm:
            read_workbook(self.path)
        self.assertIn("测试 / 第3行 / 螺栓孔个数", str(cm.exception))
        self.assertIn("测试 / 第4行 / 底板宽度", str(cm.exception))

    def test_formula_without_cache_is_an_explicit_error(self):
        row = ROW.copy()
        row[1] = "=1000+1570"
        self.write([row])
        with self.assertRaisesRegex(InputError, "公式.*缓存"):
            read_workbook(self.path)

    def test_nan_hole_outside_and_unknown_unit_are_rejected(self):
        for field, value in [("B", 1000), ("E", 800), ("F", float("inf"))]:
            values = dict(tag="P", mass_kg=1, hole_count=6, hole_width=150, hole_depth=350,
                          A=870, B=820, C=2070, D=160, E=230, F=800, elevation_m=.1, dynamic_factor=2)
            values[field] = value
            with self.assertRaises(ValueError):
                Pump(**values)
        headers = HEADERS.copy()
        headers[5] = "底板宽度(cm)"
        self.write(headers=headers)
        with self.assertRaisesRegex(InputError, "cm"):
            read_workbook(self.path)

    def test_all_sheets_and_blank_rows_and_extra_columns(self):
        w = Workbook()
        for name in ["01", "02"]:
            s = w.create_sheet(name)
            s.append(HEADERS + ["备注"])
            s.append(ROW + ["忽略备注"])
            s.append([None] * 13 + ["仅备注"])
        w.save(self.path)
        self.assertEqual(len(read_workbook(self.path).pumps), 2)

    def test_missing_and_duplicate_headers_are_reported(self):
        headers = HEADERS.copy()
        headers[5] = "底板长度"
        self.write(headers=headers)
        with self.assertRaises(InputError) as cm:
            read_workbook(self.path)
        self.assertIn("重复", str(cm.exception))
        self.assertIn("底板宽度", str(cm.exception))

    def test_old_excel_with_full_sheet_formatting(self):
        w = Workbook()
        w.active.append(HEADERS)
        w.active.append(ROW)
        w.active.cell(1048576, 16384).number_format = "0.000"
        w.save(self.path)
        self.assertEqual(len(read_workbook(self.path).pumps), 1)

    def test_invalid_workbook_leaves_existing_dwg_untouched(self):
        import pump_app
        self.write([["P"]])
        target = self.path.with_suffix(".dwg")
        target.write_bytes(b"existing-dwg")
        with patch("pumpgen.autocad.convert_to_dwg") as convert:
            self.assertEqual(pump_app.main(["--directory", self.temp.name, "--no-dialog"]), 1)
            convert.assert_not_called()
        self.assertEqual(target.read_bytes(), b"existing-dwg")


class GeometryTests(unittest.TestCase):
    def test_custom_margin_and_invalid_values(self):
        from dataclasses import replace
        p = Pump("P", 2570, 6, 150, 350, 870, 820, 2070, 160, 230, 800, .048, 1.8)
        for margin in (50, 100, 150, 200, 275.5):
            q = replace(p, foundation_margin=margin)
            self.assertGreaterEqual(q.x_margin, margin)
            self.assertGreaterEqual(q.y_margin, margin)
            self.assertGreaterEqual((q.foundation_width-q.B-q.hole_width)/2, 100)
        for margin in (0, -1, float('nan'), float('inf'), True):
            with self.assertRaises(ValueError):
                replace(p, foundation_margin=margin)

    def test_foundation_rounding_keeps_legacy_example(self):
        p = Pump("P", 2570, 6, 150, 350, 870, 820, 2070, 160, 230, 800, .048, 1.8)
        self.assertEqual((p.foundation_width, p.foundation_length), (1200, 2300))
        self.assertEqual((p.x_margin, p.y_margin), (165, 115))

    def test_wide_base_and_holes_at_ends_remain_inside_foundation(self):
        p = Pump("P", 1, 4, 150, 350, 2000, 1000, 1000, -200, 0, 1000, 0, 2)
        self.assertGreaterEqual(p.foundation_width, 2200)
        self.assertGreaterEqual(p.y_margin - p.hole_width / 2, 100)

    def test_large_pump_frames_enclose_every_entity_and_do_not_overlap(self):
        import ezdxf
        from ezdxf import bbox
        small = Pump("P-001", 2570, 6, 150, 350, 870, 820, 2070, 160, 230, 800, .048, 1.8)
        large = Pump("大设备-" + "设备名称" * 20, 12000, 6, 300, 1000,
                     20000, 19000, 60000, -4000, 1000, 29000, -.15, 2.5)
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "pump.dxf"
            panels = build_drawing([small, large, small, large, small], target)
            doc = ezdxf.readfile(target)
            audit = doc.audit()
            self.assertFalse(audit.has_errors)
            self.assertFalse(audit.has_fixes)
            for panel in panels:
                block = doc.blocks[panel.block_name]
                frame = list(block.query('LWPOLYLINE[layer=="PUMP_FRAME"]'))[0]
                fe = bbox.extents([frame])
                for entity in block:
                    e = bbox.extents([entity], fast=True)
                    if e.has_data:
                        self.assertGreaterEqual(e.extmin.x, fe.extmin.x - .01)
                        self.assertLessEqual(e.extmax.x, fe.extmax.x + .01)
                        self.assertGreaterEqual(e.extmin.y, fe.extmin.y - .01)
                        self.assertLessEqual(e.extmax.y, fe.extmax.y + .01)
            for i, a in enumerate(panels):
                for b in panels[i + 1:]:
                    self.assertTrue(a.x + a.width < b.x or b.x + b.width < a.x or
                                    a.y - a.height > b.y or b.y - b.height > a.y)


class OutputProtectionTests(unittest.TestCase):
    def test_temporary_autocad_attribute_error_is_retried(self):
        from unittest.mock import Mock
        action = Mock(side_effect=[AttributeError("Activate"), "ready"])
        with patch("pumpgen.autocad.time.sleep"):
            self.assertEqual(retry_com(action), "ready")
        self.assertEqual(action.call_count, 2)

    def test_valid_file_backs_up_old_output(self):
        with tempfile.TemporaryDirectory() as temp:
            staged, target = Path(temp) / "stage.dwg", Path(temp) / "pump.dwg"
            old, new = b"AC1027" + b"0" * 128, b"AC1027" + b"1" * 128
            target.write_bytes(old)
            staged.write_bytes(new)
            backup = publish_output(staged, target)
            self.assertEqual(backup.read_bytes(), old)
            self.assertEqual(target.read_bytes(), new)

    def test_failed_save_or_replace_never_removes_previous_output(self):
        with tempfile.TemporaryDirectory() as temp:
            staged, target = Path(temp) / "stage.dwg", Path(temp) / "pump.dwg"
            old = b"AC1027" + b"0" * 128
            target.write_bytes(old)
            staged.write_bytes(b"not-dwg")
            with self.assertRaises(AutoCADError):
                publish_output(staged, target)
            self.assertEqual(target.read_bytes(), old)
            staged.write_bytes(b"AC1027" + b"1" * 128)
            with patch("pumpgen.autocad.os.replace", side_effect=PermissionError):
                with self.assertRaises(AutoCADError):
                    publish_output(staged, target)
            self.assertEqual(target.read_bytes(), old)


if __name__ == "__main__":
    unittest.main()
