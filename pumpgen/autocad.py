"""动态COM连接，避免绑定某一个AutoCAD类型库或修改注册表。"""

import os
import re
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path


class AutoCADError(RuntimeError):
    pass


def registered_progids():
    import winreg

    found = []
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "", 0, winreg.KEY_READ | view) as root:
                for i in range(winreg.QueryInfoKey(root)[0]):
                    name = winreg.EnumKey(root, i)
                    if re.fullmatch(r"AutoCAD\.Application(?:\.\d+(?:\.\d+)?)?", name):
                        if name not in found:
                            found.append(name)
        except OSError:
            continue
    return sorted(found, key=lambda s: tuple(int(n) for n in re.findall(r"\d+", s)) or (0,), reverse=True)


def retry_com(action, timeout=90):
    import pythoncom
    import pywintypes

    deadline = time.monotonic() + timeout
    while True:
        try:
            return action()
        except AttributeError as exc:
            # pywin32动态包装器会把启动/切图时GetIDsOfNames的暂时失败
            # 表示为AttributeError，而不总是保留RPC_E_CALL_REJECTED。
            if time.monotonic() >= deadline:
                raise AutoCADError("AutoCAD接口长时间未就绪。请处理CAD窗口中的对话框后重试。") from exc
            pythoncom.PumpWaitingMessages()
            time.sleep(.5)
        except pywintypes.com_error as exc:
            code = exc.hresult & 0xFFFFFFFF
            if code not in {0x80010001, 0x8001010A, 0x8001010B}:
                raise
            if time.monotonic() >= deadline:
                raise AutoCADError("AutoCAD长时间忙碌。请关闭CAD中的对话框、结束正在执行的命令后重试。") from exc
            pythoncom.PumpWaitingMessages()
            time.sleep(.5)


def dynamic_dispatch(dispatch):
    from win32com.client import dynamic

    # 显式等待类型信息。dynamic.Dispatch默认会吞掉GetTypeInfo的暂时错误，
    # 产生无法正确区分方法/属性或缺失可选参数信息的包装器。
    typeinfo = retry_com(lambda: dispatch.GetTypeInfo())
    return retry_com(lambda: dynamic.Dispatch(dispatch, typeinfo=typeinfo))


def connect_autocad(log, preferred=None):
    import pythoncom

    candidates = [preferred] if preferred else registered_progids()
    if not candidates:
        raise AutoCADError("没有检测到已注册的AutoCAD。请先安装并正常打开一次完整AutoCAD，再运行本程序。")
    failures = []

    def ready(dispatch):
        deadline = time.monotonic() + 120
        while True:
            app = dynamic_dispatch(dispatch)
            try:
                version = retry_com(lambda: app.Version)
                # 启动早期类型信息可能尚未就绪，先访问Version再设置Visible。
                retry_com(lambda: setattr(app, "Visible", True))
                return app, version
            except AttributeError:
                if time.monotonic() >= deadline:
                    raise AutoCADError("AutoCAD启动超时，请处理CAD窗口中的启动或许可提示后重试。")
                pythoncom.PumpWaitingMessages()
                time.sleep(.5)
    # 先查找运行实例，避免在用户已经打开CAD时另外启动一套。
    for progid in candidates:
        try:
            active = pythoncom.GetActiveObject(progid).QueryInterface(pythoncom.IID_IDispatch)
            app, version = ready(active)
            log(f"已连接运行中的 {progid}，版本 {version}")
            return app, progid, version
        except Exception as exc:
            failures.append(f"{progid} 运行实例：{exc}")
    # 同一安装目录可能注册了多个版本号；仅尝试启动一次。
    attempted = set()
    import winreg
    for progid in candidates:
        try:
            try:
                clsid = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, progid + "\\CLSID")
                server = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, "CLSID\\" + clsid + "\\LocalServer32")
                signature = server.casefold()
            except OSError:
                signature = progid
            if signature in attempted:
                continue
            attempted.add(signature)
            log(f"正在启动 {progid}，首次启动可能需要稍候……")
            dispatch = pythoncom.CoCreateInstance(progid, None, pythoncom.CLSCTX_LOCAL_SERVER, pythoncom.IID_IDispatch)
            app, version = ready(dispatch)
            log(f"已连接 {progid}，版本 {version}")
            return app, progid, version
        except Exception as exc:
            failures.append(f"{progid} 启动：{exc}")
    raise AutoCADError("无法连接AutoCAD。请先手动打开CAD并处理启动/许可对话框，随后重试。\n" + "\n".join(failures))


def validate_dwg(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size < 100:
        raise AutoCADError("AutoCAD没有生成有效的DWG文件，原有输出保持不变。")
    with path.open("rb") as stream:
        signature = stream.read(6)
    if signature not in {b"AC1027", b"AC1032"}:
        raise AutoCADError(f"DWG文件头异常：{signature!r}，原有输出保持不变。")


def publish_output(staged, target):
    """先复制旧输出为备份，再原子替换；失败时旧目标仍然存在。"""
    staged, target = Path(staged), Path(target)
    validate_dwg(staged)
    backup = None
    if target.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup = target.with_name(f"{target.stem}.backup-{stamp}{target.suffix}")
        shutil.copy2(target, backup)
    try:
        os.replace(staged, target)
    except OSError as exc:
        raise AutoCADError(f"无法写入 {target.name}，请关闭正在打开该输出的CAD窗口，并确认目录可写。原文件保持不变。") from exc
    return backup


def convert_to_dwg(dxf_path, dwg_path, log, preferred=None):
    import pythoncom

    dxf_path, dwg_path = Path(dxf_path).resolve(), Path(dwg_path).resolve()
    staged = dwg_path.with_name(f".{dwg_path.stem}-{uuid.uuid4().hex}.dwg")
    document, previous, app = None, None, None
    pythoncom.CoInitialize()
    try:
        app, progid, version = connect_autocad(log, preferred)
        try:
            previous_raw = retry_com(lambda: app.ActiveDocument)
            previous = dynamic_dispatch(previous_raw._oleobj_)
        except Exception:
            pass
        # 仅打开本次生成的图纸，绝不访问用户图纸的模型空间。
        log("正在AutoCAD中打开本次图纸……")
        documents = dynamic_dispatch(retry_com(lambda: app.Documents._oleobj_))
        document = retry_com(lambda: documents.Open(str(dxf_path), False))
        # 本机可能缓存了版本专用包装器，等待类型信息后切回动态接口。
        document = dynamic_dispatch(document._oleobj_)
        retry_com(lambda: document.Activate())
        retry_com(lambda: document.SetVariable("INSUNITS", 4))
        retry_com(lambda: document.Regen(1))
        retry_com(lambda: app.ZoomExtents())
        log("正在保存DWG（AutoCAD 2013格式）……")
        # AcSaveAsType.ac2013_dwg = 60；AutoCAD 2013及之后的完整版本可读取。
        retry_com(lambda: document.SaveAs(str(staged), 60))
        retry_com(lambda: document.Close(False))
        document = None
        validate_dwg(staged)
        backup = publish_output(staged, dwg_path)
        log(f"已保存 {dwg_path}")
        if backup:
            log(f"原图备份：{backup.name}")
        return {"progid": progid, "version": version, "backup": str(backup) if backup else None}
    finally:
        if document is not None:
            try:
                retry_com(lambda: document.Close(False), timeout=10)
            except Exception:
                log(f"本次图纸未能自动关闭，请手动关闭。中间文件：{dxf_path}")
        if previous is not None:
            try:
                retry_com(lambda: previous.Activate(), timeout=10)
            except Exception:
                pass
        previous, document, app = None, None, None
        pythoncom.CoUninitialize()
