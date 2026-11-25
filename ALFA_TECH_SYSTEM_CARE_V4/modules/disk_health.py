import subprocess

def get_disk_health():
    cmd = "Get-PhysicalDisk | Select FriendlyName,MediaType,HealthStatus,OperationalStatus,Size | Format-Table -AutoSize"
    try:
        p = subprocess.run(["powershell.exe", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, timeout=30)
        return (p.stdout or p.stderr or "").strip() or "Windows no devolvió datos del disco."
    except Exception as e:
        return f"No se pudo consultar: {e}"
