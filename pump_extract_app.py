"""双击扫描同目录DWG，生成pump.xlsx；也支持拖入文件夹。"""
import argparse
import ctypes
import json
import logging
import os
import sys
import traceback
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from pumpextract import __version__
from pumpextract.cad import DrawingExporter, sha256
from pumpextract.recognize import ExtractionResult, excluded_type, extract_pump
from pumpextract.records import read_records
from pumpextract.workbook import write_workbook


def program_directory():
    return Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent


def scan_drawings(directory, recursive=False):
    files=directory.rglob('*') if recursive else directory.iterdir()
    excluded_dirs={'pump-extract-work','pump-work','dist','build','.venv-build'}
    return sorted((p for p in files if p.is_file() and p.suffix.lower()=='.dwg'
                   and not any(part in excluded_dirs for part in p.relative_to(directory).parts[:-1])
                   and p.name.lower()!='pump.dwg' and not p.name.lower().startswith(('pump.backup-','.'))),
                  key=lambda p:str(p).lower())


def message(text,error=False):
    if os.name=='nt':
        ctypes.windll.user32.MessageBoxW(None,text,'泵参数批量提取',0x10 if error else 0x40)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    parser=argparse.ArgumentParser(description='扫描卧式泵DWG，生成pump.xlsx；需本机完整AutoCAD，无需安装Python运行EXE')
    parser.add_argument('folder',nargs='?',type=Path,help='可将图纸文件夹拖到EXE上')
    parser.add_argument('--directory',type=Path,help='指定图纸目录，默认EXE同目录')
    parser.add_argument('--output-directory',type=Path,help='输出到其他目录，默认图纸目录')
    parser.add_argument('--recursive',action='store_true',help='包含子文件夹')
    parser.add_argument('--no-dialog',action='store_true',help='仅输出日志，不弹完成窗口')
    parser.add_argument('--autocad-progid',help='指定AutoCAD.Application版本，通常无需设置')
    args=parser.parse_args(argv)
    source=(args.directory or args.folder or program_directory()).resolve()
    output=(args.output_directory or source).resolve()
    log=logging.getLogger('pumpextract')
    log.setLevel(logging.INFO)
    log.handlers.clear()
    lock=None
    try:
        if not source.is_dir():
            raise ValueError(f'图纸文件夹不存在：{source}')
        output.mkdir(parents=True,exist_ok=True)
        if os.name=='nt':
            import msvcrt
            lock=(output/'.pump-extract.lock').open('a+b')
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:
                raise ValueError('同一输出目录已有提取程序在运行，请等待完成。') from exc
        handler=logging.FileHandler(output/'pump-extract.log',mode='w',encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s','%H:%M:%S'))
        log.addHandler(handler)
        if sys.stdout:
            log.addHandler(logging.StreamHandler(sys.stdout))
        log.info('泵参数批量提取 v%s；图纸目录：%s',__version__,source)
        sources=scan_drawings(source,args.recursive)
        if not sources:
            raise ValueError('没有找到厂家DWG。请把程序放入图纸文件夹，或将图纸文件夹拖到EXE上。')
        report_path=output/'pump-extract-report.json'
        previous=None
        if report_path.exists():
            try:
                previous=json.loads(report_path.read_text(encoding='utf-8'))
            except (ValueError,OSError):
                log.warning('上次报告无法读取，重跑将保守地保留旧表非空值。')
        results=[]
        with DrawingExporter(output/'pump-extract-work'/'cache',log.info,args.autocad_progid) as exporter:
            for i,path in enumerate(sources,1):
                log.info('[%d/%d] %s',i,len(sources),path.name)
                result=ExtractionResult(str(path))
                original_hash=''
                try:
                    result.source_sha256=sha256(path)
                    original_hash=result.source_sha256
                    result.skipped=excluded_type(path.stem)
                    if not result.skipped:
                        records=read_records(exporter.export(path))
                        result=extract_pump(records,path)
                        result.source_sha256=sha256(path)
                        if result.source_sha256!=original_hash:
                            raise ValueError('读取期间源图变化，请保存图纸后重试')
                    if result.skipped:
                        log.info('  跳过：%s',result.skipped)
                    else:
                        log.info('  %s；质量%s kg；孔数%s；A～F=%s',result.values.get('tag'),result.values.get('mass_kg'),
                                 result.values.get('hole_count'),[result.values.get(k) for k in 'ABCDEF'])
                        if result.error or result.notes:
                            log.warning('  %s', '；'.join(([result.error] if result.error else [])+result.notes))
                except Exception as exc:
                    result=ExtractionResult(str(path),error=f'图纸读取失败：{exc}',source_sha256=original_hash)
                    log.error('  %s',result.error)
                    log.debug(traceback.format_exc())
                results.append(result)
            cad_info=exporter.info
        active=[r for r in results if not r.skipped]
        complete=sum(not r.error and not r.validation_error and all(r.values[k] is not None for k in tuple(r.values)[:-2]) for r in active)
        errors=sum(bool(r.error) for r in active)
        summary={'version':__version__,'generated_at':datetime.now().isoformat(timespec='seconds'),
                 'input_directory':str(source),'output_directory':str(output),'scanned':len(sources),
                 'extracted':len(active),'drawing_parameters_complete':complete,'skipped':len(results)-len(active),
                 'errors':errors,'needs_review':len(active)-complete,'autocad':cad_info,
                 'units':{'mass':'kg','geometry':'mm','elevation':'m'},
                 'files':[asdict(r) for r in results]}
        if active and complete:
            summary.update(write_workbook(results,output/'pump.xlsx',previous))
        else:
            summary['rows']=[]
            log.warning('没有图纸参数齐全的记录，保留原有pump.xlsx，详情见报告。')
        stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        run=output/'pump-extract-work'/'runs'/stamp
        run.mkdir(parents=True)
        text=json.dumps(summary,ensure_ascii=False,indent=2)
        (run/'report.json').write_text(text,encoding='utf-8')
        temporary=report_path.with_suffix('.tmp')
        temporary.write_text(text,encoding='utf-8')
        os.replace(temporary,report_path)
        text=(f'扫描{len(sources)}份图纸；提取{len(active)}条，图纸参数齐全{complete}条，'
              f'待核对{len(active)-complete}条；跳过{len(results)-len(active)}份。\n'
              + (f'输出：{output / "pump.xlsx"}\n请在Excel中补填基础顶标高(m)和动力系数。' if complete else '未更新pump.xlsx，请查看识别报告。')
              + f'\n日志：{output / "pump-extract.log"}')
        log.info(text)
        if not args.no_dialog:
            message(text,bool(errors))
        return 2 if len(active)!=complete else 0
    except Exception as exc:
        log.error(str(exc))
        if sys.stderr:
            traceback.print_exc()
        if not args.no_dialog:
            message(f'未完成批量提取：{exc}\n请按提示处理后重试；详情见输出目录pump-extract.log。',True)
        return 1
    finally:
        if lock:
            lock.close()
        for handler in log.handlers[:]:
            handler.close()
            log.removeHandler(handler)


if __name__=='__main__':
    raise SystemExit(main())
