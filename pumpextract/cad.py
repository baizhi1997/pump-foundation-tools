"""隔离副本导出与内容寻址缓存。源图纸不会在AutoCAD中打开。"""
import hashlib
import json
import shutil
from pathlib import Path

from pumpgen.autocad import connect_autocad, dynamic_dispatch, retry_com


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class DrawingExporter:
    def __init__(self, work, log, preferred=None):
        self.work, self.log, self.preferred = Path(work), log, preferred
        self.app = self.documents = self.previous = None
        self.info = {}

    def __enter__(self):
        import pythoncom
        pythoncom.CoInitialize()
        return self

    def _connect(self):
        if self.app is not None:
            return
        self.app, progid, version = connect_autocad(self.log, self.preferred)
        self.info = {'progid': progid, 'version': version}
        self.documents = dynamic_dispatch(retry_com(lambda: self.app.Documents._oleobj_))
        try:
            self.previous = dynamic_dispatch(retry_com(lambda: self.app.ActiveDocument._oleobj_))
        except Exception:
            pass

    def export(self, source):
        source = Path(source).resolve()
        digest = sha256(source)
        folder = self.work / digest
        folder.mkdir(parents=True, exist_ok=True)
        target, record = folder / 'drawing.dxf', folder / 'cache.json'
        if target.is_file() and record.is_file():
            try:
                cache = json.loads(record.read_text(encoding='utf-8'))
                if cache['source_sha256'] == digest and cache['dxf_sha256'] == sha256(target):
                    if not self.info:
                        self.info = {**cache.get('autocad',{}),'cached':True}
                    self.log('使用已核验副本：' + source.name)
                    return target
            except (ValueError, KeyError, OSError):
                pass
        self._connect()
        if target.exists():
            target.unlink()
        copied = folder / 'source.dwg'
        shutil.copy2(source, copied)
        if sha256(copied) != digest:
            raise ValueError('复制期间源图发生变化，请保存图纸后重试：' + source.name)
        document = None
        try:
            raw = retry_com(lambda: self.documents.Open(str(copied), True))
            document = dynamic_dispatch(raw._oleobj_)
            retry_com(lambda: document.SaveAs(str(target), 61))
        finally:
            if document is not None:
                retry_com(lambda: document.Close(False), timeout=15)
        if sha256(source) != digest:
            raise ValueError('提取期间源图发生变化，请保存图纸后重试：' + source.name)
        record.write_text(json.dumps({'source_sha256': digest, 'dxf_sha256': sha256(target),
                                      'autocad': self.info}, ensure_ascii=False, indent=2), encoding='utf-8')
        return target

    def __exit__(self, *args):
        import pythoncom
        if self.previous is not None:
            try:
                retry_com(lambda: self.previous.Activate(), timeout=10)
            except Exception:
                pass
        self.previous = self.documents = self.app = None
        pythoncom.CoUninitialize()
