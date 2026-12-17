"""核对真实样本提取结果、原图哈希，以及补齐项目参数后的出图兼容性。"""
import argparse
import csv
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pumpextract.cad import sha256
from pumpextract.recognize import FIELDS
from pumpgen.workbook import read_workbook


def verify(directory):
    report=json.loads((directory/'pump-extract-report.json').read_text(encoding='utf-8'))
    with (ROOT/'tests'/'fixtures'/'carbonate-pumps.csv').open(encoding='utf-8',newline='') as f:
        expected=list(csv.DictReader(f))
    assert (report['scanned'],report['extracted'],report['drawing_parameters_complete'],report['skipped'])==(37,35,35,2)
    rows=report['rows']
    assert len(rows)==35
    verified=[]
    for fixture in expected:
        row=next(r for r in rows if Path(r['source']).name.startswith(fixture['source_prefix']))
        for key in FIELDS[:-2]:
            wanted=fixture[key] if key=='tag' else float(fixture[key])
            assert row['values'][key]==wanted,(fixture['source_prefix'],key,row['values'][key],wanted)
            assert key in row['evidence'],(fixture['source_prefix'],key,'无依据')
        verified.append({'source':Path(row['source']).name,'tag':row['values']['tag'],'passed':True})
    for item in report['files']:
        assert sha256(item['source'])==item['source_sha256'],item['source']
    workbook=load_workbook(directory/'pump.xlsx')
    try:
        sheet=workbook.active
        assert sheet.max_row==36
        for row in range(2,37):
            assert sheet.cell(row,12).value is None and sheet.cell(row,13).value is None
            for col,key in enumerate(FIELDS[:-2],1):
                assert sheet.cell(row,col).value==rows[row-2]['values'][key],(row,key,'Excel与识别报告不一致')
            sheet.cell(row,12,.1)
            sheet.cell(row,13,2)
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'pump.xlsx'
            workbook.save(path)
            pumps=read_workbook(path).pumps
            assert len(pumps)==35
    finally:
        workbook.close()
    return {'verified_files':verified,'source_hashes_unchanged':37,'generator_input_compatible':35,
            'project_fields_left_blank':True,'skip_count':2,'excel_sha256':sha256(directory/'pump.xlsx')}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    result=verify(args.directory.resolve())
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
