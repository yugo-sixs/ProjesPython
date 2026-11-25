import customtkinter as ctk
from tkinter import messagebox
from modules.system_info import get_system_info
from modules.maintenance import clean_temp, run_sfc_dism, empty_recycle_bin, defender_scan
from modules.network import run_ping_test
from modules.disk_health import get_disk_health
from modules.reports import create_pdf_report
from modules.i18n import TEXT

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class AlfaTechApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.lang = "es"
        self.logs = []
        self.title("ALFA TECH SYSTEM CARE V4.0")
        self.geometry("1080x700")
        self.minsize(850, 580)
        self.configure(fg_color="#071426")
        self.sidebar = ctk.CTkFrame(self, width=210, corner_radius=0, fg_color="#0b1d35")
        self.sidebar.pack(side="left", fill="y")
        ctk.CTkLabel(self.sidebar, text="🐺 ALFA TECH", font=("Segoe UI", 24, "bold"),
                    text_color="#25baff").pack(pady=(25, 4))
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
        return TEXT[self.lang].get(key, key)

    def change_lang(self, value):
        self.lang = "en" if value == "English" else "es"
        for key, btn in self.nav.items():
            btn.configure(text=self.t(key))
        self.show("dashboard")

    def clear(self, key):
        for w in self.body.winfo_children():
            w.destroy()
        self.heading.configure(text=self.t(key))

    def card(self, title, detail):
        f = ctk.CTkFrame(self.body, fg_color="#102a49", corner_radius=12)
        f.pack(fill="x", padx=12, pady=8)
        ctk.CTkLabel(f, text=title, font=("Segoe UI", 17, "bold"),
                    text_color="#36c5ff").pack(anchor="w", padx=14, pady=(10, 4))
        ctk.CTkLabel(f, text=str(detail), justify="left", wraplength=740).pack(
            anchor="w", padx=14, pady=(0, 12))

    def button(self, label, fn):
        ctk.CTkButton(self.body, text=label, height=40, command=fn).pack(fill="x", padx=16, pady=6)

    def log(self, value):
        self.logs.append(value)

    def show(self, page):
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
            self.card("Mantenimiento", "Ejecuta tareas individualmente. Algunas requieren administrador.")
            self.button("Limpiar temporales del usuario", self.clean)
            self.button("DISM + SFC (puede tardar)", self.repair)
            self.button("Vaciar papelera", self.recycle)
            self.button("Análisis rápido de Defender", self.defender)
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
        r = run_ping_test()
        self.card("Resultado de red", r)
        self.log("Prueba de red ejecutada.")

    def clean(self):
        if messagebox.askyesno("Confirmar", "Se eliminarán temporales accesibles del usuario. ¿Continuar?"):
            r = clean_temp(); self.card("Limpieza", r); self.log(r)

    def repair(self):
        if messagebox.askyesno("Confirmar", "DISM y SFC pueden tardar bastante. ¿Iniciar?"):
            r = run_sfc_dism(); self.card("Reparación Windows", r); self.log("DISM/SFC ejecutados.")

    def recycle(self):
        if messagebox.askyesno("Confirmar", "Vaciar la papelera no se puede deshacer. ¿Continuar?"):
            r = empty_recycle_bin(); self.card("Papelera", r); self.log(r)

    def defender(self):
        if messagebox.askyesno("Confirmar", "¿Solicitar análisis rápido de Microsoft Defender?"):
            r = defender_scan(); self.card("Defender", r); self.log(r)

    def report(self):
        p = create_pdf_report(get_system_info(), self.logs)
        messagebox.showinfo("Reporte creado", f"Guardado en:\n{p}")

if __name__ == "__main__":
    AlfaTechApp().mainloop()
