"""真实EXE验收：默认目录、中文路径、无Python PATH、重跑保护及AutoCAD2018。"""
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pumpextract.cad import sha256
from tools.verify_extractor import verify


def run(exe,args,env,label):
    path=exe.parent/(label+'.log')
    start=time.monotonic()
    with path.open('wb') as log:
        result=subprocess.run([str(exe),*args,'--no-dialog'],cwd=os.environ.get('TEMP',str(exe.parent)),
                              env=env,stdout=log,stderr=subprocess.STDOUT,timeout=900,check=False)
    print(f'{label}：返回码{result.returncode}，用时{time.monotonic()-start:.1f}秒，日志{path}',flush=True)
    return result.returncode


def main():
    source=ROOT/'pics'/'碳酸锂车间'
    target=ROOT/'build'/'批量提取 中文路径测试'/datetime.now().strftime('%Y%m%d-%H%M%S')
    target.mkdir(parents=True)
    exe=target/'PumpExtractor.exe'
    shutil.copy2(ROOT/'dist'/'PumpExtractor'/'PumpExtractor.exe',exe)
    originals={}
    for path in source.iterdir():
        if path.suffix.lower()=='.dwg':
            originals[path.name]=sha256(path)
            shutil.copy2(path,target/path.name)
    reuse_cache='--reuse-cache' in sys.argv
    if reuse_cache:
        shutil.copytree(source/'pump-extract-work'/'cache',target/'pump-extract-work'/'cache')
    env=os.environ.copy()
    windows=Path(env.get('SystemRoot',r'C:\Windows'))
    env['PATH']=os.pathsep.join(str(windows/p) for p in ('System32','.','System32/Wbem'))
    env.pop('PYTHONHOME',None);env.pop('PYTHONPATH',None)
    env['PYTHONIOENCODING']='utf-8'
    assert shutil.which('python',path=env['PATH']) is None
    assert run(exe,[],env,'首次默认目录运行')==0
    verified=verify(target)
    workbook=load_workbook(target/'pump.xlsx')
    sheet=workbook.active
    sheet['B2'],sheet['L2'],sheet['M2']=1111,-.2,1.75
    sheet['S2']='验收：保留人工修改'
    workbook.save(target/'pump.xlsx');workbook.close()
    edited_hash=sha256(target/'pump.xlsx')
    assert run(exe,[],env,'重跑保护')==0
    report=json.loads((target/'pump-extract-report.json').read_text(encoding='utf-8'))
    assert sha256(report['backup'])==edited_hash
    workbook=load_workbook(target/'pump.xlsx')
    sheet=workbook.active
    assert (sheet['B2'].value,sheet['L2'].value,sheet['M2'].value)==(1111,-.2,1.75)
    assert '验收：保留人工修改' in sheet['S2'].value
    assert sheet.max_row==36
    workbook.close()
    assert run(exe,[],env,'第三次运行保留备注')==0
    workbook=load_workbook(target/'pump.xlsx')
    assert '验收：保留人工修改' in workbook.active['S2'].value
    assert (workbook.active['B2'].value,workbook.active['L2'].value,workbook.active['M2'].value)==(1111,-.2,1.75)
    workbook.close()
    empty=target/'空文件夹保护测试'
    empty.mkdir()
    shutil.copy2(target/'pump.xlsx',empty/'pump.xlsx')
    old_hash=sha256(empty/'pump.xlsx')
    assert run(exe,['--directory',str(empty)],env,'无图纸保护')==1
    assert sha256(empty/'pump.xlsx')==old_hash
    fresh2024=target/'AutoCAD2024 全新读取'
    fresh2024.mkdir()
    shutil.copy2(next(p for p in target.glob('*.dwg') if p.name.startswith('104-')),fresh2024/'厂家卧式泵 图纸.dwg')
    assert run(exe,['--directory',str(fresh2024),'--autocad-progid','AutoCAD.Application.24.3'],env,'AutoCAD2024全新副本')==0
    fresh_report=json.loads((fresh2024/'pump-extract-report.json').read_text(encoding='utf-8'))
    assert fresh_report['rows'][0]['values']==report['rows'][0]['values']
    assert fresh_report['autocad']['progid']=='AutoCAD.Application.24.3'
    older=target/'AutoCAD2018 实测'
    older.mkdir()
    for path in sorted(target.glob('*.dwg')):
        if path.name.startswith(('104-','105-','123-','138-','140-')):
            shutil.copy2(path,older/path.name)
    older_exit=run(exe,['--directory',str(older),'--autocad-progid','AutoCAD.Application.22'],env,'AutoCAD2018导出')
    old_report=json.loads((older/'pump-extract-report.json').read_text(encoding='utf-8'))
    assert (old_report['scanned'],old_report['extracted'],old_report['skipped'])==(5,3,2)
    assert old_report['autocad']['progid']=='AutoCAD.Application.22'
    if older_exit==0:
        assert len(old_report['rows'])==3
        for row in old_report['rows']:
            original=next(r for r in report['rows'] if Path(r['source']).name==Path(row['source']).name)
            assert row['values']==original['values']
    for name,digest in originals.items():
        assert sha256(source/name)==digest
        assert sha256(target/name)==digest
    result={'exe_sha256':sha256(exe),'test_directory':str(target),'path_without_python':env['PATH'],
            'initial_run_uses_verified_cache':reuse_cache,'three_runs_preserve_manual_notes':True,
            'first_run':verified,'rerun_preserves_manual_fields':True,'backup_matches_previous_excel':True,
            'no_dwg_preserves_existing_excel':True,'original_dwg_hashes_unchanged':len(originals),
            'fresh_autocad2024':fresh_report['autocad'],'renamed_dwg_matches_original':True,
            'autocad2018':old_report['autocad'],'autocad2018_exit_code':older_exit,
            'autocad2018_errors':[item['error'] for item in old_report['files'] if item['error']],
            'autocad2018_matches_2024':3 if older_exit==0 else 0}
    (ROOT/'build'/'extraction-packaged-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
    if older_exit:
        raise SystemExit(older_exit)


if __name__=='__main__':
    main()
