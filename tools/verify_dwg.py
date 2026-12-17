"""开发验证：重新打开实际DWG，核对块、孔、标注和单位。"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pumpgen.autocad import connect_autocad, retry_com
from pumpgen.drawing import number
from pumpgen.workbook import read_workbook


def main():
    from win32com.client import CastTo
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--progid")
    args = parser.parse_args()
    directory = args.directory.resolve()
    pumps = read_workbook(directory / "pump.xlsx").pumps
    app, progid, version = connect_autocad(print, args.progid)
    previous = retry_com(lambda: app.ActiveDocument)
    before = retry_com(lambda: (str(previous.Name), int(previous.ModelSpace.Count)))
    # AutoCAD查询块内标注Measurement时会更新内存中的标注缓存，需可写打开。
    # 结束时Close(False)，不保存，不改变被验证文件。
    doc = retry_com(lambda: app.Documents.Open(str(directory / "pump.dwg"), False))
    try:
        retry_com(lambda: doc.Regen(1))
        space = retry_com(lambda: doc.ModelSpace)
        refs = [retry_com(lambda: space.Item(i)) for i in range(retry_com(lambda: space.Count))]
        assert len(refs) == len(pumps), (len(refs), len(pumps))
        types = Counter()
        dimensions = 0
        for i, pump in enumerate(pumps, 1):
            ref = retry_com(lambda: CastTo(refs[i - 1], "IAcadBlockReference"))
            assert retry_com(lambda: ref.ObjectName) == "AcDbBlockReference"
            assert retry_com(lambda: ref.Name) == f"PUMP_ITEM_{i:04d}"
            # 在未保存的验证会话中分解副本；AutoCAD对块定义内的Measurement
            # 有写事务限制，分解到模型空间后可真实计算标注测量值。
            entities = retry_com(lambda: ref.Explode())
            texts, holes, measured = [], 0, []
            for entity in entities:
                kind = retry_com(lambda: entity.ObjectName)
                types[kind] += 1
                if kind == "AcDbMText":
                    texts.append(retry_com(lambda: CastTo(entity, "IAcadMText").TextString))
                if kind == "AcDbBlockReference":
                    holes += 1
                if "Dimension" in kind:
                    measured.append(retry_com(lambda: CastTo(entity, "IAcadDimRotated").Measurement))
                    dimensions += 1
            assert holes == pump.hole_count, (i, holes)
            text = "\n".join(texts)
            assert pump.tag in text, (i, pump.tag)
            load = (f"静荷载 {number(pump.mass_kn)} kN" if pump.mass_kn is not None
                    else f"设备质量 {number(pump.mass_kg)} kg")
            assert load in text, i
            assert f"基础顶标高 {number(pump.elevation_m)} m" in text, i
            for expected in [pump.foundation_width, pump.foundation_length, pump.B]:
                assert any(abs(actual - expected) < 1e-5 for actual in measured), (i, expected, measured)
        result = {"progid": progid, "version": version, "pump_count": len(refs),
                  "dimension_count": dimensions, "entity_types_inside_pump_blocks": dict(types),
                  "dwg_size": (directory / "pump.dwg").stat().st_size,
                  "signature": (directory / "pump.dwg").read_bytes()[:6].decode("ascii"),
                  "units": retry_com(lambda: int(doc.GetVariable("INSUNITS"))), "status": "passed"}
        assert result["units"] == 4
        print(json.dumps(result, ensure_ascii=False, indent=2))
        (directory / "dwg-verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        retry_com(lambda: doc.Close(False))
        try:
            retry_com(lambda: previous.Activate())
        except AttributeError:
            pass
    assert before == retry_com(lambda: (str(previous.Name), int(previous.ModelSpace.Count))), "原有图纸被改变"


if __name__ == "__main__":
    main()
