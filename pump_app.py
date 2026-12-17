"""默认双击即可完成：pump.xlsx -> pump.dwg。"""

import argparse
import ctypes
import json
import logging
import os
import sys
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path

from pumpgen import __version__


def program_directory():
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def message(text, error=False):
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, text, "泵基础提资", 0x10 if error else 0x40)
    else:
        print(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description="自动读取同目录pump.xlsx，输出pump.dwg")
    parser.add_argument("--directory", type=Path, help="测试用：指定输入输出目录；默认程序所在目录")
    parser.add_argument("--no-dialog", action="store_true", help="不显示完成/错误对话框")
    parser.add_argument("--check-only", action="store_true", help="仅检查Excel，不调用AutoCAD")
    parser.add_argument("--dxf-only", action="store_true", help="仅生成中间DXF，不调用AutoCAD")
    parser.add_argument("--autocad-progid", help="测试用：指定AutoCAD.Application版本")
    args = parser.parse_args(argv)
    directory = (args.directory or program_directory()).resolve()
    log = logging.getLogger("pumpgen")
    log.setLevel(logging.INFO)
    log.handlers.clear()
    lock_stream = None
    try:
        if os.name == "nt":
            import msvcrt
            lock_stream = (directory / ".pump.lock").open("a+b")
            lock_stream.seek(0)
            try:
                msvcrt.locking(lock_stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                text = "同目录已有一个提资程序正在运行，请等待其完成。"
                if not args.no_dialog:
                    message(text, True)
                elif sys.stderr:
                    print(text, file=sys.stderr)
                return 1
        handler = logging.FileHandler(directory / "pump.log", mode="w", encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
        log.addHandler(handler)
        if sys.stdout:
            log.addHandler(logging.StreamHandler(sys.stdout))
        log.info("泵基础提资 v%s；目录：%s", __version__, directory)
        from pumpgen.workbook import read_workbook
        data = read_workbook(directory / "pump.xlsx")
        counts = Counter(p.sheet for p in data.pumps)
        log.info("输入检查通过：%d台泵，%d个工作表；质量kg，标高m，几何尺寸mm", len(data.pumps), len(counts))
        for sheet, count in counts.items():
            log.info("工作表 %s：%d台", sheet, count)
        for warning in data.warnings:
            log.warning(warning)
        if args.check_only:
            return 0
        from pumpgen.drawing import build_drawing
        # 每次保留独立中间文件，可在CAD转换失败时恢复；不覆盖用户的pump.dxf。
        work = directory / "pump-work" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        work.mkdir(parents=True)
        dxf_path = work / "pump.dxf"
        panels = build_drawing(data.pumps, dxf_path, log.info)
        report = {"version": __version__, "generated_at": datetime.now().isoformat(timespec="seconds"),
                  "input": str(directory / "pump.xlsx"),
                  "units": {"mass": "kg", "elevation": "m", "geometry": "mm"},
                  "count": len(data.pumps), "sheets": dict(counts), "warnings": data.warnings,
                  "panels": [vars(panel) for panel in panels], "dxf": str(dxf_path)}
        if args.dxf_only:
            report["status"] = "dxf-only"
            log.info("中间DXF：%s", dxf_path)
        else:
            from pumpgen.autocad import convert_to_dwg
            report["autocad"] = convert_to_dwg(dxf_path, directory / "pump.dwg", log.info, args.autocad_progid)
            report["status"] = "success"
            report["dwg"] = str(directory / "pump.dwg")
        (directory / "pump-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if not args.no_dialog:
            output = dxf_path if args.dxf_only else directory / "pump.dwg"
            warning = "\n单位或重复位号提示已记录在pump.log，请核对。" if data.warnings else ""
            message(f"已生成{len(data.pumps)}台泵的提资图。\n{output}{warning}")
        return 0
    except Exception as exc:
        detail = str(exc)
        log.error(detail)
        log.debug(traceback.format_exc())
        # 完整堆栈用于排错；用户对话框只展示可读的原因。
        for h in log.handlers:
            h.flush()
        try:
            with (directory / "pump.log").open("a", encoding="utf-8") as stream:
                stream.write("\n" + traceback.format_exc())
        except OSError:
            pass
        if not args.no_dialog:
            if len(detail) > 2400:
                detail = detail[:2400] + "\n……其余错误见pump.log。"
            message(f"未能生成提资图。\n{detail}\n\n请按提示修正后重新运行，详情见程序目录的pump.log。", True)
        return 1
    finally:
        if lock_stream:
            lock_stream.close()
        for h in log.handlers[:]:
            h.close()
            log.removeHandler(h)


if __name__ == "__main__":
    raise SystemExit(main())
