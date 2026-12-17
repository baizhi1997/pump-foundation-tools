"""在安装了requirements-build.txt的干净Python环境运行此脚本。"""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


def assemble_release(root, package):
    manual = root / "docs" / "foundation.md"
    if not manual.is_file():
        manual = root / "README.md"
    shutil.copy2(manual, package / "使用说明.md")
    if not (package / "pump.xlsx").exists():
        sample = root / "pump.xlsx"
        shutil.copy2(sample if sample.is_file() else root / "templates" / "pump.xlsx", package / "pump.xlsx")
    shutil.copy2(root / "templates" / "pump.xlsx", package / "pump-空白模板.xlsx")
    files = ["PumpFoundation.exe", "pump.xlsx", "pump-空白模板.xlsx", "使用说明.md"]
    if (package / "使用说明.pdf").is_file():
        files.append("使用说明.pdf")
    verification = root / "docs" / "verification.md"
    if verification.exists():
        (package / "docs").mkdir(exist_ok=True)
        shutil.copy2(verification, package / "docs" / "verification.md")
        files.append("docs/verification.md")
    archive = root / "dist" / "PumpFoundation-v1.0.0-win64.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in files:
            bundle.write(package / name, "PumpFoundation/" + name)
    print(f"可分发目录：{package}")
    print(f"可分发压缩包：{archive}")
    print("双击PumpFoundation.exe，自动读取同目录pump.xlsx，输出pump.dwg。")


def main():
    root = Path(__file__).resolve().parents[1]
    package = root / "dist" / "PumpFoundation"
    package.mkdir(parents=True, exist_ok=True)
    if "--package-only" in sys.argv:
        assemble_release(root, package)
        return
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
               "--name", "PumpFoundation", "--distpath", str(package),
               "--workpath", str(root / "build" / "pyinstaller"), "--specpath", str(root / "build"),
               "--collect-data", "ezdxf", "--hidden-import", "win32timezone",
               "--hidden-import", "win32com.client", "--hidden-import", "pythoncom",
               str(root / "pump_app.py")]
    subprocess.run(command, cwd=root, check=True)
    assemble_release(root, package)


if __name__ == "__main__":
    main()
