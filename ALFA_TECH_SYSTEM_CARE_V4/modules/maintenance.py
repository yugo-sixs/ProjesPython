import tempfile, shutil, subprocess
from pathlib import Path
import os

def _run(args, timeout=7200):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return f"Código: {p.returncode}\n{((p.stdout or '') + (p.stderr or '')).strip()[-1600:]}"
    except Exception as e:
        return f"No se pudo ejecutar: {e}"

def clean_temp():
    folder = Path(tempfile.gettempdir())
    deleted = skipped = 0
    for item in folder.iterdir():
        try:
            if item.is_dir() and not item.is_symlink(): shutil.rmtree(item)
            else: item.unlink()
            deleted += 1
        except Exception: skipped += 1
    return f"Elementos eliminados: {deleted}. Omitidos/bloqueados: {skipped}."

def run_sfc_dism():
    a = _run(["DISM.exe", "/Online", "/Cleanup-Image", "/RestoreHealth"])
    b = _run(["sfc.exe", "/scannow"])
    return "DISM:\n" + a + "\n\nSFC:\n" + b

def empty_recycle_bin():
    return _run(["powershell.exe", "-NoProfile", "-Command",
                 "Clear-RecycleBin -Force -ErrorAction Stop"], timeout=600)

def defender_scan():
    exe = r"C:\Program Files\Windows Defender\MpCmdRun.exe"
    if not os.path.exists(exe):
        return "No se encontró MpCmdRun.exe en la ruta estándar. Verifica Microsoft Defender."
    return _run([exe, "-Scan", "-ScanType", "1"], timeout=3600)
