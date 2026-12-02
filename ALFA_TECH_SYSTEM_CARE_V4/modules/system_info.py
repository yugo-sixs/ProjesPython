import platform, shutil, psutil

def get_system_info():
    ram = psutil.virtual_memory()
    disk = shutil.disk_usage("C:\\\\")
    return {
        "Sistema operativo": f"{platform.system()} {platform.release()}",
        "CPU": platform.processor() or "No disponible",
        "RAM": f"{ram.total / 1024**3:.1f} GB total / {ram.available / 1024**3:.1f} GB disponible",
        "Disco C": f"{disk.free / 1024**3:.1f} GB libres de {disk.total / 1024**3:.1f} GB",
        "Arquitectura": platform.machine(),
        "Python": platform.python_version()
    }
