from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from models import PartnerCheck


FONT_DIR = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("ReportRegular", str(FONT_DIR / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("ReportBold", str(FONT_DIR / "VeraBd.ttf")))
VIENNA = ZoneInfo("Europe/Vienna")

SOURCES = ("VIES", "BMF Fake Company List", "HFU List", "Firmenbuch", "GISA")
NAMES = {"VIES": SOURCES[0], "BMF": SOURCES[1], "HFU": SOURCES[2], "Firmenbuch": SOURCES[3], "GISA": SOURCES[4]}
VALUES = {
    "checked": ("Checked", "Geprüft"),
    "missing_input": ("Missing input", "Eingabe fehlt"),
    "unavailable": ("Unavailable", "Nicht verfügbar"),
    "not_implemented": ("Not implemented", "Nicht implementiert"),
    "no_findings": ("No findings", "Keine Auffälligkeiten"),
    "review_required": ("Review required", "Überprüfung erforderlich"),
    "inconclusive": ("Inconclusive", "Nicht eindeutig"),
    "complete": ("Complete", "Vollständig"),
    "partial": ("Incomplete", "Unvollständig"),
    "valid": ("Valid VAT number", "Gültige UID-Nummer"),
    "invalid": ("Invalid VAT number", "Ungültige UID-Nummer"),
    "confirmed_match": ("Confirmed match", "Bestätigter Treffer"),
    "possible_match": ("Possible match", "Möglicher Treffer"),
    "no_match": ("No match found", "Kein Treffer"),
    "listed": ("Listed", "Eingetragen"),
    "not_listed": ("Not listed", "Nicht eingetragen"),
    "found": ("Found", "Gefunden"),
    "active": ("Active", "Aktiv"),
    "inactive": ("Inactive", "Inaktiv"),
    "ambiguous_match": ("Ambiguous match", "Nicht eindeutiger Treffer"),
    "no_record": ("No record found", "Kein Eintrag gefunden"),
    "unknown": ("Unknown", "Unbekannt"),
}
INPUTS = {
    "vat_number": ("VAT / UID number", "UID-Nummer"),
    "firmenbuch_number": ("Firmenbuch number", "Firmenbuchnummer"),
    "company_name": ("Company name", "Firmenname"),
    "gisa_number": ("GISA licence number", "GISA-Gewerbeberechtigungsnummer"),
}


def render_check_report(check: PartnerCheck, language: str, initiated_by: str | None) -> bytes:
    german = language == "de"

    def label(en: str, de: str) -> str:
        return de if german else en

    unavailable = label("Not available", "Nicht verfügbar")

    def status(value: str | None) -> str:
        labels = VALUES.get(value, (unavailable, unavailable))
        return label(*labels)

    def date(value: datetime | str | None) -> str:
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value)
            except ValueError:
                return unavailable
        if not isinstance(value, datetime):
            return unavailable
        value = value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(VIENNA)
        return value.strftime("%d.%m.%Y, %H:%M:%S %Z (UTC%z)")

    navy, teal, muted = colors.HexColor("#102e5b"), colors.HexColor("#075c60"), colors.HexColor("#53647c")
    title = ParagraphStyle("ReportTitle", fontName="ReportBold", fontSize=24, leading=29, textColor=navy, spaceAfter=12)
    section = ParagraphStyle("ReportSection", fontName="ReportBold", fontSize=12, leading=16, textColor=teal, spaceAfter=4)
    body = ParagraphStyle("ReportBody", fontName="ReportRegular", fontSize=9, leading=13, textColor=navy)
    aside = ParagraphStyle("ReportAside", parent=body, textColor=muted, spaceAfter=5)

    def para(text: str, style: ParagraphStyle = body) -> Paragraph:
        return Paragraph(escape(text), style)

    def line(caption: str, value: object) -> Paragraph:
        return para(f"{caption}: {value if value is not None and value != '' else unavailable}")

    story = [
        para("BizPartnerCheck", aside),
        para(label("Partner check report", "Geschäftspartner-Prüfbericht"), title),
        line(label("Check ID", "Prüf-ID"), str(check.id)),
        line(label("Primary identifier", "Primäre Kennung"), check.identifier),
        *[line(label(*INPUTS[key]), value) for key, value in (check.inputs or {}).items() if key in INPUTS and value],
        line(label("Check recorded at", "Prüfung gespeichert am"), date(check.checked_at)),
        line(label("Initiated by", "Gestartet von"), initiated_by),
        line(label("Overall result", "Gesamtergebnis"), status(check.overall_result)),
        line(label("Completion", "Vollständigkeit"), status(check.completion)),
        Spacer(1, 14),
    ]
    saved = {NAMES.get(row.get("source"), row.get("name")): row for row in check.sources}
    for name in SOURCES:
        source = saved.get(name, {})
        checked = source.get("status") == "checked"
        attempted = source.get("status") == "unavailable"
        details = source.get("details") or {}
        finding = source.get("finding")
        if finding is None and name == "VIES" and checked and isinstance(source.get("valid"), bool):
            finding = "valid" if source["valid"] else "invalid"
        caption = label("Lookup attempted at", "Abfrage versucht am") if attempted else label("Checked at", "Geprüft am")
        lines = [
            para(label("BMF Fake Company List", "BMF-Liste der Scheinunternehmen") if name == SOURCES[1] else name, section),
            line(label("Status", "Status"), status(source.get("status"))),
            line(label("Finding", "Ergebnis"), status(finding)),
            line(caption, date(source.get("checked_at") if checked or attempted else None)),
        ]
        if name == SOURCES[1]:
            lines.append(line(label("Reference data retrieved at", "Referenzdaten abgerufen am"),
                              date(details.get("dataset_imported_at") or details.get("dataset_retrieved_at"))))
            if details.get("dataset_stale"):
                lines.append(para(label("List older than 24 hours when checked.", "Liste war bei der Prüfung älter als 24 Stunden.")))
        fields = details.get("missing_fields") or details.get("any_of_fields") or []
        if fields:
            lines.append(line(label("Required input", "Erforderliche Eingabe"),
                              ", ".join(label(*INPUTS[field]) for field in fields if field in INPUTS)))
        elif message := (source.get("error") or {}).get("message"):
            lines.append(line(label("Source message", "Meldung der Quelle"), message))

        # Keep the heading and first line together, even for long evidence.
        story.extend([KeepTogether(lines[:2]), *lines[2:], Spacer(1, 10)])

    story.append(para(label(
        "The contracting decision remains with your organisation.",
        "Die Entscheidung über den Vertrag bleibt bei Ihrer Organisation.",
    ), aside))

    def footer(canvas, document):
        canvas.setFont("ReportRegular", 8)
        canvas.setFillColor(muted)
        canvas.drawString(46, 27, f"BizPartnerCheck  |  #{check.id}")
        canvas.drawRightString(A4[0] - 46, 27, f"{label('Page', 'Seite')} {document.page}")

    output = BytesIO()
    report = SimpleDocTemplate(
        output, pagesize=A4, title=f"BizPartnerCheck #{check.id}",
        leftMargin=46, rightMargin=46, topMargin=38, bottomMargin=42,
    )
    report.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
