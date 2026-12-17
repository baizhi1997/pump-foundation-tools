"""实际运行EXE，验证无Python PATH、中文空格路径、备份与失败保护。"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from openpyxl import load_workbook


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    source = root / "dist" / "PumpFoundation" / "PumpFoundation.exe"
    directory = root / "build" / "中文 路径测试"
    directory.mkdir(parents=True, exist_ok=True)
    exe = directory / source.name
    shutil.copy2(source, exe)
    shutil.copy2(root / "pump.xlsx", directory / "pump.xlsx")
    input_hash = digest(directory / "pump.xlsx")
    env = os.environ.copy()
    windows_root = os.environ.get("SystemRoot", "C:\\Windows")
    env["PATH"] = str(Path(windows_root) / "System32") + ";" + windows_root
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)

    def run():
        return subprocess.run([str(exe), "--no-dialog"], cwd=env["TEMP"], env=env,
                              timeout=300, check=False).returncode

    print("运行EXE：中文及空格路径，PATH中没有Python……", flush=True)
    assert run() == 0
    assert digest(directory / "pump.xlsx") == input_hash
    original_dwg = digest(directory / "pump.dwg")
    print("再次运行EXE：核对旧DWG备份……", flush=True)
    assert run() == 0
    backups = list(directory.glob("pump.backup-*.dwg"))
    assert any(digest(backup) == original_dwg for backup in backups)
    report = json.loads((directory / "pump-report.json").read_text(encoding="utf-8"))
    assert report["status"] == "success" and report["count"] == 127
    assert (directory / "pump.dwg").read_bytes()[:6] == b"AC1027"
    unchanged = digest(directory / "pump.dwg")
    book = load_workbook(directory / "pump.xlsx")
    book["01"]["B2"] = None
    book.save(directory / "pump.xlsx")
    book.close()
    print("运行错误表格：核对返回失败、定位错误且保留已有DWG……", flush=True)
    assert run() == 1
    assert digest(directory / "pump.dwg") == unchanged
    assert "01 / 第2行 / 设备质量" in (directory / "pump.log").read_text(encoding="utf-8")
    shutil.copy2(root / "pump.xlsx", directory / "pump.xlsx")
    result = {"status": "passed", "executable_sha256": digest(exe), "pump_count": report["count"],
              "tests": ["中文和空格路径", "从其他目录启动", "PATH无Python", "原始Excel保持不变",
                        "真实AutoCAD生成DWG", "重复运行备份旧图", "错误表格保留旧图并定位错误"],
              "autocad": report["autocad"]}
    (root / "build" / "packaged-verification.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
