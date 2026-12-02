# ALFA TECH SYSTEM CARE V4.0

Proyecto fuente Python + CustomTkinter para Windows. El historial de clientes no está incluido.

## Abrir y ejecutar en VS Code
1. Extrae el ZIP y abre la carpeta `ALFA_TECH_SYSTEM_CARE_V4`.
2. Abre Terminal > Nueva terminal.
3. Ejecuta:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

Si PowerShell bloquea la activación, ejecuta `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` en esa terminal.

## Compilar EXE
Ejecuta `build.bat` o usa:

```powershell
pyinstaller --noconfirm --clean --onefile --windowed --uac-admin --name "ALFA_TECH_SYSTEM_CARE" main.py
```

El EXE quedará en `dist\ALFA_TECH_SYSTEM_CARE.exe`. La opción `--uac-admin` solicita permisos de administrador al iniciar.

## Módulos
- `main.py`: interfaz.
- `modules/system_info.py`: información de Windows, CPU, RAM y disco.
- `modules/maintenance.py`: limpieza, DISM/SFC, papelera y Defender.
- `modules/network.py`: prueba ping.
- `modules/disk_health.py`: estado resumido expuesto por Windows.
- `modules/reports.py`: reporte PDF.
- `modules/i18n.py`: textos ES/EN.

## Mantenimiento completo
La pantalla Mantenimiento ofrece un solo botón que ejecuta, en secuencia, la limpieza de temporales, DISM + SFC, el vaciado de la papelera y el análisis rápido de Defender. Se solicita confirmación antes de comenzar; si la aplicación no está elevada, Windows mostrará UAC para pedir permisos de administrador. La interfaz muestra el porcentaje informado por cada tarea, actividad sin porcentaje cuando Windows no lo ofrece y un indicador circular de pasos terminados. Las consolas de los comandos se mantienen ocultas. El vaciado de la papelera es irreversible.

## Precauciones y limitaciones
- Probar primero en un equipo de laboratorio y solo usar con autorización.
- Guardar documentos y respaldar datos antes de tareas de reparación.
- La limpieza omite archivos bloqueados.
- `HealthStatus` de Windows no es un diagnóstico SMART completo.
- No se muestran temperaturas porque Windows no las expone de forma uniforme en todos los equipos.
- Defender solo recibe la orden de iniciar un análisis rápido; no garantiza detectar todas las amenazas.
- El EXE no está firmado y puede mostrar advertencia de SmartScreen.
- Esta versión es una base inicial y requiere pruebas reales en Windows antes de uso comercial.
