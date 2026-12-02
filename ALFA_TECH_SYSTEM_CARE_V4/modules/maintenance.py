import tempfile, shutil, subprocess, threading, queue, time, re
from pathlib import Path
import os
import ctypes


def is_admin():
    """Return whether this process has an elevated Windows token."""
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def relaunch_as_admin(args):
    """Start this app again with a UAC prompt and the supplied arguments."""
    if os.name != "nt":
        return False

    import sys
    executable = sys.executable
    if getattr(sys, "frozen", False):
        parameters = subprocess.list2cmdline(args)
    else:
        # pythonw.exe runs the elevated GUI without opening a console window.
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if pythonw.exists():
            executable = str(pythonw)
        script = str(Path(sys.argv[0]).resolve())
        parameters = subprocess.list2cmdline([script, *args])

    try:
        shell_execute = ctypes.windll.shell32.ShellExecuteW
        shell_execute.argtypes = [
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
            ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int,
        ]
        shell_execute.restype = ctypes.c_void_p
        result = shell_execute(
            None, "runas", executable, parameters, None, 1
        )
        return result is not None and result > 32
    except (AttributeError, OSError):
        return False

def _run(args, timeout=7200, progress_callback=None, progress_start=0, progress_span=100):
    """Run a command without a console and forward any reported percentages."""
    startupinfo = None
    creationflags = 0
    if os.name == "nt":
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        creationflags = subprocess.CREATE_NO_WINDOW

    try:
        p = subprocess.Popen(
            args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", bufsize=1,
            startupinfo=startupinfo, creationflags=creationflags,
        )
        output = queue.Queue()

        def read_output():
            try:
                for line in p.stdout:
                    output.put(line)
            finally:
                output.put(None)

        threading.Thread(target=read_output, daemon=True).start()
        chunks = []
        finished_reading = False
        started = time.monotonic()
        while p.poll() is None or not finished_reading:
            if time.monotonic() - started > timeout:
                p.kill()
                p.wait()
                raise subprocess.TimeoutExpired(args, timeout)
            try:
                line = output.get(timeout=0.2)
            except queue.Empty:
                continue
            if line is None:
                finished_reading = True
                continue
            chunks.append(line)
            if progress_callback:
                matches = re.findall(r"(\d+(?:\.\d+)?)\s*%", line)
                if matches:
                    percent = max(0.0, min(100.0, float(matches[-1])))
                    progress_callback(progress_start + progress_span * percent / 100)

        stdout = "".join(chunks).strip()
        return f"Código: {p.returncode}\n{stdout[-1600:]}"
    except Exception as e:
        return f"No se pudo ejecutar: {e}"

def clean_temp(progress_callback=None):
    folder = Path(tempfile.gettempdir())
    try:
        items = list(folder.iterdir())
    except OSError as exc:
        return f"No se pudo leer la carpeta temporal: {exc}"
    total = len(items)
    deleted = skipped = 0
    last_percent = -1
    if progress_callback:
        progress_callback(0 if total else 100)
    for index, item in enumerate(items, start=1):
        try:
            if item.is_dir() and not item.is_symlink(): shutil.rmtree(item)
            else: item.unlink()
            deleted += 1
        except Exception: skipped += 1
        if progress_callback:
            percent = int(index * 100 / total)
            if percent != last_percent:
                progress_callback(percent)
                last_percent = percent
    return f"Elementos eliminados: {deleted}. Omitidos/bloqueados: {skipped}."

def run_sfc_dism(progress_callback=None):
    a = _run(
        ["DISM.exe", "/Online", "/Cleanup-Image", "/RestoreHealth"],
        progress_callback=progress_callback, progress_start=0, progress_span=50,
    )
    b = _run(
        ["sfc.exe", "/scannow"], progress_callback=progress_callback,
        progress_start=50, progress_span=50,
    )
    if progress_callback:
        progress_callback(100)
    return "DISM:\n" + a + "\n\nSFC:\n" + b

def empty_recycle_bin(progress_callback=None):
    if progress_callback:
        progress_callback(None)
    return _run(["powershell.exe", "-NoProfile", "-Command",
                 "Clear-RecycleBin -Force -ErrorAction Stop"], timeout=600)

def defender_scan(progress_callback=None):
    if progress_callback:
        progress_callback(None)
    exe = r"C:\Program Files\Windows Defender\MpCmdRun.exe"
    if not os.path.exists(exe):
        return "No se encontró MpCmdRun.exe en la ruta estándar. Verifica Microsoft Defender."
    return _run([exe, "-Scan", "-ScanType", "1"], timeout=3600,
                progress_callback=progress_callback)
