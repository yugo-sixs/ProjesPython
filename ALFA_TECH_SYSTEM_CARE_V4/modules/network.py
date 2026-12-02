import subprocess

def run_ping_test(host="1.1.1.1"):
    try:
        p = subprocess.run(["ping", "-n", "4", host], capture_output=True, text=True, timeout=25)
        return ((p.stdout or "") + (p.stderr or "")).strip() or f"Ping finalizó: {p.returncode}"
    except Exception as e:
        return f"Error en la prueba: {e}"
