import json
import tempfile
import unittest
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import ezdxf
from openpyxl import Workbook, load_workbook

from pumpextract.rules import hole_dimensions, parse_bolts
from pumpextract.records import Dimension, DrawingRecords, Text, read_records
from pumpextract.recognize import extract_pump
from pumpextract.workbook import write_workbook
from pumpgen.workbook import read_workbook


def sample(chain=False):
    def dim(value,x1,x2,y):
        return Dimension(value,x1,100,x2,100,x2,y,0)
    dims=[dim(1800,0,1800,0),dim(125,0,125,130),dim(300,0,300,70),
          dim(600,300,900,140),dim(720,2200,2920,0),dim(670,2225,2895,60)]
    dims.append(dim(600,900,1500,70) if chain else dim(1200,300,1500,70))
    texts=[Text('设备位号：P-TEST-A/B',0,-300),Text('设备名称：样本卧式泵',0,-330),
           Text('SLZAO100-3500',0,-360),Text('静载荷：1042Kg',0,-390),Text('6-M16x300',600,100)]
    return DrawingRecords(texts,dims,[(-100,-500,3200,1800)])


class HoleRuleTests(unittest.TestCase):
    def test_bolt_formats(self):
        for text in ('6-M16x300', '6—M16×300', '6 - M16 X 300 GB799-88'):
            self.assertEqual(parse_bolts(text), (6, 16, 300))
        self.assertIsNone(parse_bolts('法兰 6-%%C18'))

    def test_reference_table_and_manufacturer_minimum(self):
        self.assertEqual(hole_dimensions(16, 300, [])[:2], (100, 320))
        self.assertEqual(hole_dimensions(12, 220, [])[:2], (80, 240))
        width, depth, _ = hole_dimensions(12, 220, ['做100X100方形孔，孔深度大于220mm。'])
        self.assertEqual((width, depth), (100, 240))

    def test_no_extrapolation_and_strict_minimum(self):
        self.assertIsNone(hole_dimensions(18, 333, [])[0])
        self.assertIsNone(hole_dimensions(18, 333, [])[1])
        self.assertIsNone(hole_dimensions(16, 300, ['孔深度大于320mm'])[1])
        self.assertEqual(hole_dimensions(16, 300, ['孔深400mm'])[:2], (100, 400))


class RecognitionTests(unittest.TestCase):
    def test_chained_and_total_hole_dimensions_match(self):
        for chain in (False,True):
            result=extract_pump(sample(chain),'任意厂家图.dwg')
            self.assertEqual([result.values[k] for k in 'ABCDEF'],[720,670,1800,125,300,600])
            self.assertEqual(result.values['mass_kg'],1042)
            self.assertIsNone(result.values['elevation_m'])

    def test_unequal_pitch_is_not_forced_to_average(self):
        drawing=sample(True)
        drawing.dimensions[-1].x2=1550
        drawing.dimensions[-1].value=650
        result=extract_pump(drawing,'unknown.dwg')
        self.assertIsNone(result.values['F'])
        self.assertIn('尺寸链',''.join(result.notes))

    def test_outside_frame_dimensions_do_not_change_result(self):
        drawing=sample()
        extra=deepcopy(drawing.dimensions)
        for dim in extra:
            dim.y1+=5000; dim.y2+=5000; dim.ly+=5000
            if dim.value==1200:
                dim.value=1300
        drawing.dimensions.extend(extra)
        self.assertEqual(extract_pump(drawing,'unknown.dwg').values['F'],600)

    def test_ambiguous_width_view_is_not_chosen_arbitrarily(self):
        drawing=sample()
        drawing.frames=[]
        drawing.dimensions.extend([Dimension(600,3300,100,3900,100,3900,0,0),
                                   Dimension(550,3325,100,3875,100,3875,60,0)])
        self.assertIsNone(extract_pump(drawing,'x.dwg').values['A'])

    def test_mirror_and_external_outlet(self):
        drawing=sample()
        drawing.dimensions[1].x2=-125
        self.assertEqual(extract_pump(drawing,'x.dwg').values['D'],-125)
        drawing=sample()
        for d in drawing.dimensions:
            d.x1=-d.x1;d.x2=-d.x2;d.lx=-d.lx
        drawing.frames=[]
        result=extract_pump(drawing,'x.dwg')
        self.assertEqual([result.values[k] for k in 'DEF'],[125,300,600])

    def test_exclusions_missing_units_and_multiple_tags(self):
        self.assertTrue(extract_pump(sample(),'LY40-160.dwg').skipped)
        self.assertTrue(extract_pump(sample(),'AYG200.dwg').skipped)
        drawing=sample()
        drawing.texts[3].text='静载荷：1042'
        self.assertIsNone(extract_pump(drawing,'x.dwg').values['mass_kg'])
        drawing.texts.append(Text('设备位号：P-OTHER',0,-200))
        self.assertTrue(extract_pump(drawing,'x.dwg').error)

    def test_dxf_dimension_override_and_display_precision(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'x.dxf'
            doc=ezdxf.new('R2013')
            model=doc.modelspace()
            dim=model.add_linear_dim(base=(0,-50),p1=(0,0),p2=(140.0006,0),override={'dimdec':0})
            dim.render()
            dim=model.add_linear_dim(base=(0,-100),p1=(0,0),p2=(500.3,0),text='500')
            dim.render()
            doc.saveas(path)
            records=read_records(path)
            self.assertEqual([d.value for d in records.dimensions],[140,500])


class ExcelExtractionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'pump.xlsx'
        self.result=extract_pump(sample(),'sample.dwg')

    def tearDown(self):
        self.temp.cleanup()

    def test_blank_project_fields_and_generator_compatibility(self):
        report=write_workbook([self.result],self.path)
        workbook=load_workbook(self.path)
        sheet=workbook.active
        self.assertIsNone(sheet['L2'].value)
        self.assertEqual(sheet['L2'].fill.fgColor.rgb[-6:],'FFF2CC')
        self.assertIn('原生标注',sheet['K2'].comment.text)
        sheet['L2'],sheet['M2']=.125,1.8
        workbook.save(self.path)
        workbook.close()
        data=read_workbook(self.path)
        self.assertEqual((len(data.pumps),data.pumps[0].F),(1,600))
        self.assertEqual(report['excel_rows'],1)

    def test_rerun_preserves_manual_values_and_updates_unchanged_fields(self):
        report=write_workbook([self.result],self.path)
        workbook=load_workbook(self.path)
        sheet=workbook.active
        sheet['B2'],sheet['L2'],sheet['M2']=1100,-.15,2
        sheet['S2']='请保留我的备注'
        sheet['T1'],sheet['T2']='现场备注','用户追加的列也保留'
        workbook.save(self.path);workbook.close()
        fresh=deepcopy(self.result)
        fresh.values['mass_kg']=1200
        fresh.values['C']=2000
        report=write_workbook([fresh],self.path,report)
        workbook=load_workbook(self.path)
        sheet=workbook.active
        self.assertEqual((sheet['B2'].value,sheet['H2'].value,sheet['L2'].value,sheet['M2'].value),
                         (1100,2000,-.15,2))
        self.assertIn('请保留我的备注',sheet['S2'].value)
        self.assertEqual(sheet['T2'].value,'用户追加的列也保留')
        self.assertEqual(sheet['B2'].fill.fgColor.rgb[-6:],'FCE4D6')
        workbook.close()
        self.assertTrue(Path(report['backup']).exists())
        write_workbook([fresh],self.path,report)
        workbook=load_workbook(self.path)
        self.assertIn('请保留我的备注',workbook.active['S2'].value)
        self.assertEqual(workbook.active['T2'].value,'用户追加的列也保留')
        workbook.close()

    def test_duplicate_rows_and_unmatched_old_rows_are_retained(self):
        write_workbook([self.result],self.path)
        other=deepcopy(self.result)
        other.source=str(Path('other.dwg').resolve())
        write_workbook([self.result,other],self.path)
        workbook=load_workbook(self.path)
        self.assertEqual(workbook.active.max_row,3)
        self.assertIn('位号重复',workbook.active['S2'].value)
        workbook.close()
        fresh=deepcopy(self.result)
        fresh.values['tag']='P-NEW'
        fresh.source=str(Path('new.dwg').resolve())
        write_workbook([fresh],self.path)
        workbook=load_workbook(self.path)
        self.assertEqual(workbook.active.max_row,4)
        workbook.close()

    def test_failed_publication_keeps_previous_workbook(self):
        report=write_workbook([self.result],self.path)
        before=self.path.read_bytes()
        with patch('pumpextract.workbook.os.replace',side_effect=PermissionError('locked')):
            with self.assertRaises(PermissionError):
                write_workbook([self.result],self.path,report)
        self.assertEqual(self.path.read_bytes(),before)

    def test_unrelated_excel_is_not_overwritten(self):
        workbook=Workbook()
        workbook.active.append(['用户其他资料'])
        workbook.save(self.path);workbook.close()
        before=self.path.read_bytes()
        with self.assertRaises(ValueError):
            write_workbook([self.result],self.path)
        self.assertEqual(self.path.read_bytes(),before)


if __name__ == '__main__':
    unittest.main()
