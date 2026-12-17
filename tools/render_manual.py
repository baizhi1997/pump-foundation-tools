"""将使用说明 Markdown 渲染为 HTML，并可调用本机 Edge 导出 PDF。"""

import argparse
import html
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

CSS = """
@page { size:A4; margin:18mm 16mm; }
* { box-sizing:border-box; }
body { margin:0; color:#243244; font-family:"Microsoft YaHei","SimSun",sans-serif; font-size:10pt; line-height:1.65; }
h1 { font-size:22pt; line-height:1.3; color:#174c69; margin:0 0 18pt; padding-bottom:12pt; border-bottom:3pt solid #287d96; }
h2 { font-size:13.5pt; color:#174c69; margin:20pt 0 8pt; padding:4pt 0 4pt 8pt; border-left:3pt solid #287d96; background:#f0f5f7; break-after:avoid; }
p { margin:0 0 9pt; orphans:3; widows:3; }
strong { color:#123d55; }
code { font-family:Consolas,"Microsoft YaHei",monospace; font-size:9pt; background:#eff3f6; padding:1pt 3pt; border-radius:2pt; overflow-wrap:anywhere; }
pre { padding:10pt 12pt; background:#eff3f6; border:0.5pt solid #d8e2e8; white-space:pre-wrap; overflow-wrap:anywhere; break-inside:avoid; line-height:1.6; }
pre code { padding:0; background:none; }
ul { margin:6pt 0 12pt; padding-left:18pt; }
li { margin:0 0 6pt; break-inside:avoid; }
table { width:100%; border-collapse:collapse; table-layout:fixed; margin:10pt 0 13pt; font-size:8.7pt; line-height:1.55; }
thead { display:table-header-group; }
tr { break-inside:avoid; }
th { color:white; background:#245b78; text-align:left; font-weight:600; }
td,th { padding:5pt 7pt; border:0.5pt solid #cbd7df; overflow-wrap:anywhere; }
tbody tr:nth-child(even) { background:#f4f7f9; }
"""


def inline(value):
    parts = re.split(r"(`[^`]+`)", value)
    return "".join(
        "<code>" + html.escape(p[1:-1]) + "</code>"
        if p.startswith("`")
        else re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(p))
        for p in parts
    )


def render_html(source: Path, target_html: Path):
    lines = source.read_text(encoding="utf-8").splitlines()
    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("```"):
            code = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            blocks.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
            i += 1
        elif line.startswith("|"):
            table = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [x.strip() for x in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", x.replace(" ", "")) for x in cells):
                    table.append(cells)
                i += 1
            blocks.append(
                '<table><colgroup><col style="width:35%"><col style="width:40%"><col style="width:25%"></colgroup><thead><tr>'
                + "".join("<th>" + inline(c) + "</th>" for c in table[0])
                + "</tr></thead><tbody>"
                + "".join("<tr>" + "".join("<td>" + inline(c) + "</td>" for c in row) + "</tr>" for row in table[1:])
                + "</tbody></table>"
            )
        elif line.startswith("#"):
            match = re.match(r"^(#{1,6})\s+(.*)", line)
            level = len(match[1])
            blocks.append(f"<h{level}>" + inline(match[2]) + f"</h{level}>")
            i += 1
        elif line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append("<li>" + inline(lines[i][2:]) + "</li>")
                i += 1
            blocks.append("<ul>" + "".join(items) + "</ul>")
        else:
            paragraph = []
            while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "|", "- ", "```")):
                paragraph.append(lines[i])
                i += 1
            blocks.append("<p>" + inline(" ".join(paragraph)) + "</p>")

    title = html.escape(lines[0].lstrip("# ")) if lines else source.stem
    document = (
        '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>'
        + title
        + "</title><style>"
        + CSS
        + "</style></head><body>"
        + "".join(blocks)
        + "</body></html>"
    )
    target_html.parent.mkdir(parents=True, exist_ok=True)
    target_html.write_text(document, encoding="utf-8")
    return target_html


def find_edge():
    for candidate in (
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    raise FileNotFoundError("未找到 Microsoft Edge (msedge.exe)，无法渲染 PDF。")


def html_to_pdf(html_path: Path, pdf_path: Path):
    edge = find_edge()
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as profile_dir:
        cmd = [
            str(edge),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            f"--user-data-dir={profile_dir}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path.resolve()}",
            html_path.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True)
    if not pdf_path.is_file() or pdf_path.stat().st_size == 0:
        raise RuntimeError(f"PDF 生成失败：{pdf_path}")
    return pdf_path


def main():
    parser = argparse.ArgumentParser(description="将使用说明 Markdown 渲染为 HTML/PDF")
    parser.add_argument("program", nargs="?", default="PumpFoundation", help="dist 下的程序目录名")
    parser.add_argument("--input", type=Path, help="指定 Markdown 路径")
    parser.add_argument("--pdf", action="store_true", help="调用本机 Edge 导出同目录 使用说明.pdf")
    parser.add_argument("--output-pdf", type=Path, help="指定输出 PDF 路径")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    source = args.input or (root / "dist" / args.program / "使用说明.md")
    target_html = root / "build" / f"{args.program.lower()}-manual.html"
    render_html(source, target_html)
    print(target_html)
    if args.pdf or args.output_pdf:
        target_pdf = args.output_pdf or (root / "dist" / args.program / "使用说明.pdf")
        html_to_pdf(target_html, target_pdf)
        print(target_pdf)


if __name__ == "__main__":
    main()
