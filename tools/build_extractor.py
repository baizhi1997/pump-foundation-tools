"""单独打包DWG提取程序，不覆盖已有出图程序。"""
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


def package(root):
    target = root / "dist" / "PumpExtractor"
    shutil.copy2(root / "docs" / "extractor.md", target / "使用说明.md")
    files = ["PumpExtractor.exe", "使用说明.md"]
    references = target / "参考表"
    for name in ("方孔尺寸.png", "螺栓孔深表.png"):
        src = root / name
        if src.is_file():
            references.mkdir(exist_ok=True)
            shutil.copy2(src, references / name)
            files.append(f"参考表/{name}")
    if (target / "使用说明.pdf").is_file():
        files.append("使用说明.pdf")
    verification = root / "docs" / "extractor-verification.md"
    if verification.exists():
        shutil.copy2(verification, target / "测试说明.md")
        files.append("测试说明.md")
    archive = root / "dist" / "PumpExtractor-v1.0.0-win64.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in files:
            bundle.write(target / name, "PumpExtractor/" + name)
    print("程序目录：", target)
    print("压缩包：", archive)


def main():
    root = Path(__file__).resolve().parents[1]
    target = root / "dist" / "PumpExtractor"
    target.mkdir(parents=True, exist_ok=True)
    if "--package-only" not in sys.argv:
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--console",
                        "--name", "PumpExtractor", "--distpath", str(target),
                        "--workpath", str(root / "build" / "pyinstaller-extractor"),
                        "--specpath", str(root / "build"), "--collect-data", "ezdxf",
                        "--hidden-import", "win32timezone", "--hidden-import", "win32com.client",
                        "--hidden-import", "pythoncom", str(root / "pump_extract_app.py")], cwd=root, check=True)
    package(root)


if __name__ == "__main__":
    main()
