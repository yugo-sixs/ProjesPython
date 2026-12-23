from pathlib import Path
from datetime import datetime
import os

def create_pdf_report(system_info, logs):
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "AlfaTechSystemCare" / "reports"
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"AlfaTech_{datetime.now():%Y%m%d_%H%M%S}.pdf"
    styles = getSampleStyleSheet()
    story = [Paragraph("ALFA TECH SOLUTIONS", styles["Title"]),
             Paragraph("ALFA TECH SYSTEM CARE - Reporte técnico", styles["Heading2"]),
             Paragraph(datetime.now().strftime("%d/%m/%Y %H:%M:%S"), styles["Normal"]),
             Spacer(1, 12), Paragraph("Información del equipo", styles["Heading2"])]
    for k, v in system_info.items():
        story.append(Paragraph(f"<b>{k}:</b> {str(v).replace('&','&amp;').replace('<','&lt;')}", styles["BodyText"]))
    story.append(Spacer(1, 12))
    story.append(Paragraph("Registro de esta sesión", styles["Heading2"]))
    for line in logs or ["Sin acciones registradas."]:
        story.append(Paragraph(str(line).replace("&","&amp;").replace("<","&lt;"), styles["BodyText"]))
    SimpleDocTemplate(str(path), pagesize=A4).build(story)
    return str(path)
