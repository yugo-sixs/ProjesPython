import customtkinter as ctk
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from PIL import Image
from modules.system_info import get_system_info
from modules.maintenance import (
    clean_temp, run_sfc_dism, empty_recycle_bin, defender_scan,
    is_admin, relaunch_as_admin,
)
from modules.network import run_ping_test
from modules.disk_health import get_disk_health
from modules.reports import create_pdf_report
from modules.i18n import TEXT

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

MAINTENANCE_STEPS = (
    "Limpieza de temporales",
    "Reparación de Windows (DISM + SFC)",
    "Vaciado de papelera",
    "Análisis rápido de Defender",
)
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
APP_ICON_PATH = APP_DIR / "assets" / "lobo_python.ico"

class AlfaTechApp(ctk.CTk):
    def __init__(self):
        """Prepara la ventana, el menú lateral y el contenido inicial del sistema."""
        super().__init__()
        self.lang = "es"
        self.logs = []
        self.current_page = None
        self.maintenance_running = False
        self.maintenance_completed = 0
        self.current_step_progress = 0
        self.progress_indeterminate = False
        self.maintenance_status_text = "Listo para iniciar."
        self.step_percentages = {index: 0 for index in range(1, 5)}
        self.indeterminate_steps = set()
        self.step_progress_widgets = {}
        self.title("ALFA TECH SYSTEM CARE V4.0")
        if APP_ICON_PATH.exists():
            self.iconbitmap(default=str(APP_ICON_PATH))
        self.geometry("1080x700")
        self.minsize(850, 580)
        self.configure(fg_color="#071426")
        self.sidebar = ctk.CTkFrame(self, width=210, corner_radius=0, fg_color="#0b1d35")
        self.sidebar.pack(side="left", fill="y")
        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.pack(pady=(25, 4))
        if APP_ICON_PATH.exists():
            icon_image = Image.open(APP_ICON_PATH).convert("RGBA")
            self.brand_icon = ctk.CTkImage(
                light_image=icon_image, dark_image=icon_image, size=(58, 58)
            )
            ctk.CTkLabel(brand, text="", image=self.brand_icon).pack(side="left", padx=(0, 7))
        ctk.CTkLabel(brand, text="ALFA TECH", font=("Segoe UI", 24, "bold"),
                    text_color="#25baff").pack(side="left")
        ctk.CTkLabel(self.sidebar, text="SYSTEM CARE V4.0").pack(pady=(0, 20))
        self.nav = {}
        for key in ("dashboard", "hardware", "disks", "network", "maintenance", "reports", "about"):
            b = ctk.CTkButton(self.sidebar, text=self.t(key), anchor="w", fg_color="transparent",
                            hover_color="#123b61", command=lambda k=key: self.show(k))
            b.pack(fill="x", padx=10, pady=4)
            self.nav[key] = b
            
        ctk.CTkLabel(self.sidebar, text="ALFA TECH SOLUTIONS\nSoporte técnico profesional",
                    text_color="#8fa9c5").pack(side="bottom", pady=20)
        self.main = ctk.CTkFrame(self, fg_color="#071426")
        self.main.pack(side="right", fill="both", expand=True, padx=16, pady=16)
        bar = ctk.CTkFrame(self.main, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 12))
        self.heading = ctk.CTkLabel(bar, text="", font=("Segoe UI", 25, "bold"))
        self.heading.pack(side="left")
        self.lang_menu = ctk.CTkOptionMenu(bar, values=["Español", "English"], command=self.change_lang)
        self.lang_menu.set("Español")
        self.lang_menu.pack(side="right")
        self.body = ctk.CTkScrollableFrame(self.main, fg_color="#0b1d35")
        self.body.pack(fill="both", expand=True)
        self.show("dashboard")

    def t(self, key):
        """Obtiene el texto traducido para la página o etiqueta indicada por `key`."""
        return TEXT[self.lang].get(key, key)

    def change_lang(self, value):
        """Cambia el idioma de la interfaz y actualiza las etiquetas de navegación."""
        self.lang = "en" if value == "English" else "es"
        for key, btn in self.nav.items():
            btn.configure(text=self.t(key))
        self.show("dashboard")

    def clear(self, key):
        """Detiene barras activas, limpia el contenido actual y actualiza el título."""
        for widgets in getattr(self, "step_progress_widgets", {}).values():
            try:
                widgets["bar"].stop()
            except tk.TclError:
                pass
        for w in self.body.winfo_children():
            w.destroy()
        self.heading.configure(text=self.t(key))

    def card(self, title, detail):
        """Agrega al área central una tarjeta con título y detalle."""
        f = ctk.CTkFrame(self.body, fg_color="#102a49", corner_radius=12)
        f.pack(fill="x", padx=12, pady=8)
        ctk.CTkLabel(f, text=title, font=("Segoe UI", 17, "bold"),
                    text_color="#36c5ff").pack(anchor="w", padx=14, pady=(10, 4))
        ctk.CTkLabel(f, text=str(detail), justify="left", wraplength=740).pack(
            anchor="w", padx=14, pady=(0, 12))

    def button(self, label, fn):
        """Crea un botón en el área central y lo conecta con la función `fn`."""
        button = ctk.CTkButton(self.body, text=label, height=40, command=fn)
        button.pack(fill="x", padx=16, pady=6)
        return button

    def log(self, value):
        """Guarda una acción o resultado para incluirlo en el reporte de sesión."""
        self.logs.append(value)

    def show(self, page):
        """Dibuja la página solicitada: panel, hardware, discos, red o mantenimiento."""
        self.current_page = page
        self.clear(page)
        if page == "dashboard":
            d = get_system_info()
            self.card("ALFA TECH SYSTEM CARE", "Diagnóstico y mantenimiento de Windows")
            self.card("Estado del equipo", "\n".join(f"{k}: {v}" for k, v in d.items()))
            self.card("Aviso", "Guarda tu trabajo y respalda datos antes de ejecutar reparaciones.")
        elif page == "hardware":
            for k, v in get_system_info().items():
                self.card(k.replace("_", " ").title(), v)
        elif page == "disks":
            self.card("Estado de almacenamiento", get_disk_health())
            self.button("Actualizar", lambda: self.show("disks"))
        elif page == "network":
            self.card("Conectividad", "Prueba ICMP a 1.1.1.1. El firewall puede bloquear ping.")
            self.button("Ejecutar ping", self.network)
        elif page == "maintenance":
            self.card("Mantenimiento completo", "Ejecuta en secuencia: limpieza de temporales, reparación de Windows (DISM + SFC), vaciado de papelera y análisis rápido de Microsoft Defender. Puede tardar bastante y el vaciado de papelera no se puede deshacer.")
            progress_panel = ctk.CTkFrame(self.body, fg_color="#102a49", corner_radius=12)
            progress_panel.pack(fill="x", padx=12, pady=8)
            self.steps_canvas = tk.Canvas(
                progress_panel, width=92, height=92, bg="#102a49",
                highlightthickness=0,
            )
            self.steps_canvas.pack(side="left", padx=(14, 8), pady=10)
            self.steps_canvas.create_oval(
                12, 12, 80, 80, outline="#28425e", width=7,
            )
            self.steps_arc = self.steps_canvas.create_arc(
                12, 12, 80, 80, start=90, extent=0, style=tk.ARC,
                outline="#25baff", width=7,
            )
            self.steps_text = self.steps_canvas.create_text(
                46, 46, text=f"{self.maintenance_completed}/4",
                fill="white", font=("Segoe UI", 13, "bold"),
            )
            progress_details = ctk.CTkFrame(progress_panel, fg_color="transparent")
            progress_details.pack(side="left", fill="x", expand=True, padx=8, pady=10)
            self.progress_task_label = ctk.CTkLabel(
                progress_details, text=self.maintenance_status_text,
                anchor="w", justify="left", wraplength=620,
            )
            self.progress_task_label.pack(fill="x", pady=(0, 5))
            self._draw_completed_steps()
            self.step_progress_widgets = {}
            for index, label in enumerate(MAINTENANCE_STEPS, start=1):
                step_row = ctk.CTkFrame(self.body, fg_color="#102a49", corner_radius=10)
                step_row.pack(fill="x", padx=12, pady=4)
                step_label = ctk.CTkLabel(
                    step_row, text="", anchor="w", justify="left", wraplength=740,
                )
                step_label.pack(fill="x", padx=12, pady=(8, 2))
                step_bar = ctk.CTkProgressBar(
                    step_row, mode="determinate", height=12, progress_color="#25baff",
                )
                step_bar.pack(fill="x", padx=12, pady=(2, 9))
                self.step_progress_widgets[index] = {"label": step_label, "bar": step_bar}
                self._refresh_step_progress(index)
            self.maintenance_button = self.button(
                "Ejecutar mantenimiento completo (administrador)", self.start_full_maintenance
            )
            self.maintenance_button.configure(state="disabled" if self.maintenance_running else "normal")
        elif page == "reports":
            self.card("Reporte PDF", "Crea un reporte con datos del equipo y las acciones de esta sesión.")
            self.button("Generar reporte PDF", self.report)
            box = ctk.CTkTextbox(self.body, height=180)
            box.pack(fill="both", padx=16, pady=10)
            box.insert("end", "\n".join(self.logs) or "Sin acciones registradas.")
            box.configure(state="disabled")
        else:
            self.card("Acerca de", "ALFA TECH SOLUTIONS | Herramienta de apoyo técnico.")
            self.card("Limitaciones", "SMART resumido depende del controlador. Windows no expone temperaturas en todos los equipos. Defender solo inicia un análisis; no garantiza detectar todas las amenazas.")

    def network(self):
        """Ejecuta una prueba de conectividad y muestra y registra su resultado."""
        r = run_ping_test()
        self.card("Resultado de red", r)
        self.log("Prueba de red ejecutada.")

    def start_full_maintenance(self):
        """Confirma el mantenimiento completo y solicita elevación si se necesita."""
        if self.maintenance_running:
            return
        confirmed = messagebox.askyesno(
            "Confirmar mantenimiento completo",
            "Se limpiarán archivos temporales, se ejecutarán DISM y SFC, se vaciará "
            "la papelera (acción irreversible) y se solicitará un análisis rápido "
            "de Defender. El proceso puede tardar bastante. ¿Continuar?",
            icon="warning",
        )
        if not confirmed:
            return

        if not is_admin():
            if relaunch_as_admin(["--run-full-maintenance"]):
                self.destroy()
            else:
                messagebox.showerror(
                    "Se requieren permisos de administrador",
                    "No se pudo iniciar la solicitud UAC. Acepta el aviso de Windows "
                    "o ejecuta la aplicación como administrador e inténtalo de nuevo.",
                )
            return

        self.run_full_maintenance()

    def run_full_maintenance(self):
        """Reinicia los indicadores y lanza en segundo plano las cuatro tareas."""
        if self.maintenance_running:
            return
        self.maintenance_completed = 0
        self.step_percentages = {index: 0 for index in range(1, 5)}
        self.indeterminate_steps.clear()
        self.current_step_progress = 0
        self.progress_indeterminate = False
        self.maintenance_running = True
        if self.current_page == "maintenance":
            self._draw_completed_steps()
            for index in range(1, 5):
                self._refresh_step_progress(index)
        if self.current_page == "maintenance" and hasattr(self, "maintenance_button"):
            self.maintenance_button.configure(state="disabled")

        tasks = list(zip(MAINTENANCE_STEPS, (
            clean_temp, run_sfc_dism, empty_recycle_bin, defender_scan,
        )))
        threading.Thread(
            target=self._run_maintenance_tasks, args=(tasks,), daemon=True
        ).start()

    def _set_maintenance_status(self, text):
        """Actualiza el texto de estado, tanto en memoria como en la pantalla."""
        self.maintenance_status_text = text
        if self.current_page == "maintenance" and hasattr(self, "progress_task_label"):
            if self.progress_task_label.winfo_exists():
                self.progress_task_label.configure(text=text)

    def _draw_completed_steps(self):
        """Redibuja el círculo con el número de pasos de mantenimiento terminados."""
        if not hasattr(self, "steps_canvas") or not self.steps_canvas.winfo_exists():
            return
        extent = -360 * min(self.maintenance_completed, 4) / 4
        self.steps_canvas.itemconfigure(self.steps_arc, extent=extent)
        self.steps_canvas.itemconfigure(
            self.steps_text, text=f"{self.maintenance_completed}/4"
        )

    def _update_step_progress(self, index, label, percent):
        """Actualiza el porcentaje y el estado visible de una tarea específica."""
        self.maintenance_status_text = f"Paso {index} de 4: {label}"
        self.current_step_progress = 0 if percent is None else int(percent)
        if percent is None:
            self.progress_indeterminate = True
            self.indeterminate_steps.add(index)
        else:
            self.step_percentages[index] = self.current_step_progress
            self.indeterminate_steps.discard(index)
            self.progress_indeterminate = False
        if self.current_page == "maintenance" and hasattr(self, "progress_task_label"):
            self.progress_task_label.configure(text=self.maintenance_status_text)
            self._refresh_step_progress(index)

    def _refresh_step_progress(self, index):
        """Sincroniza la barra y la etiqueta del paso con el progreso guardado."""
        widgets = self.step_progress_widgets.get(index)
        if not widgets or not widgets["bar"].winfo_exists():
            return
        bar = widgets["bar"]
        if index in self.indeterminate_steps and self.maintenance_running:
            if bar.cget("mode") != "indeterminate":
                bar.configure(mode="indeterminate")
                bar.start()
            state = "En curso · porcentaje no disponible"
        else:
            try:
                bar.stop()
            except tk.TclError:
                pass
            bar.configure(mode="determinate")
            percent = self.step_percentages[index]
            bar.set(percent / 100)
            if index <= self.maintenance_completed:
                state = "Completado · 100%"
            elif percent:
                state = f"En curso · {percent}%"
            elif self.maintenance_running and index == self.maintenance_completed + 1:
                state = "En curso · 0%"
            else:
                state = "Pendiente · 0%"
        widgets["label"].configure(text=f"{index}. {MAINTENANCE_STEPS[index - 1]} — {state}")

    def _run_maintenance_tasks(self, tasks):
        """Ejecuta las tareas en orden y envía avances y resultados a la interfaz."""
        results = []
        for index, (label, task) in enumerate(tasks, start=1):
            def report_progress(percent, step=index, task_label=label):
                """Programa en la ventana la actualización de avance del paso."""
                self.after(0, self._update_step_progress, step, task_label, percent)

            report_progress(None)
            try:
                result = task(progress_callback=report_progress)
            except Exception as exc:
                result = f"Error: {exc}"
            results.append((label, result))
            self.after(0, self._record_maintenance_result, index, label, result)
        self.after(0, self._finish_maintenance, results)

    def _record_maintenance_result(self, index, label, result):
        """Registra el resultado de un paso y actualiza su barra y el círculo."""
        entry = f"{label}:\n{result}"
        self.log(entry)
        self.maintenance_completed = index
        self.current_step_progress = 100
        self.step_percentages[index] = 100
        self.indeterminate_steps.discard(index)
        self.progress_indeterminate = False
        self.maintenance_status_text = f"Paso {index} de 4 completado: {label}"
        if self.current_page == "maintenance":
            self.card(label, result)
            if hasattr(self, "progress_task_label") and self.progress_task_label.winfo_exists():
                self.progress_task_label.configure(text=self.maintenance_status_text)
            self._refresh_step_progress(index)
            self._draw_completed_steps()

    def _finish_maintenance(self, results):
        """Marca el flujo como finalizado, habilita el botón y avisa al usuario."""
        self.maintenance_running = False
        self._set_maintenance_status("Mantenimiento completo. Revisa los resultados de cada tarea abajo.")
        self.current_step_progress = 100
        if self.current_page == "maintenance" and hasattr(self, "maintenance_button"):
            if self.maintenance_button.winfo_exists():
                self.maintenance_button.configure(state="normal")
        messagebox.showinfo(
            "Mantenimiento finalizado",
            f"Se completaron las {len(results)} tareas. Revisa los resultados en "
            "Mantenimiento o en el reporte de esta sesión.",
        )

    def report(self):
        """Genera un PDF con la información actual del equipo y el registro de sesión."""
        p = create_pdf_report(get_system_info(), self.logs)
        messagebox.showinfo("Reporte creado", f"Guardado en:\n{p}")

if __name__ == "__main__":
    app = AlfaTechApp()
    if "--run-full-maintenance" in sys.argv:
        app.show("maintenance")
        app.after(800, app.run_full_maintenance)
    app.mainloop()
