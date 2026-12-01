"""Build a printable, structured PDF from an immutable audit report snapshot."""
from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _text(value) -> str:
    if value is None or value == "":
        return "Non renseigné"
    if isinstance(value, (dict, list)):
        value = str(value)
    return escape(str(value)).replace("\n", "<br/>")


def _paragraph(value, style) -> Paragraph:
    return Paragraph(_text(value), style)


def render_audit_report_pdf(snapshot: dict, version_number: int, digest: str, approval_events: list[dict] | None = None) -> bytes:
    """Render a controlled PDF copy; approval/signature is handled by the workflow."""
    output = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=18, leading=22, alignment=TA_CENTER, spaceAfter=8 * mm,
    ))
    styles.add(ParagraphStyle(
        name="SectionHeading", parent=styles["Heading2"], fontName="Helvetica-Bold",
        fontSize=12, leading=15, textColor=colors.HexColor("#243b64"),
        spaceBefore=5 * mm, spaceAfter=2 * mm, keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="SubHeading", parent=styles["Heading3"], fontName="Helvetica-Bold",
        fontSize=10, leading=13, spaceBefore=3 * mm, spaceAfter=1.5 * mm,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="BodySmall", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=8.5, leading=11, spaceAfter=1.5 * mm,
    ))
    styles.add(ParagraphStyle(
        name="Meta", parent=styles["BodyText"], fontName="Helvetica",
        fontSize=7, leading=9, textColor=colors.HexColor("#475569"),
    ))

    engagement = snapshot.get("engagement") or {}
    summary = snapshot.get("summary") or {}
    story = [
        Paragraph("RAPPORT D’AUDIT", styles["ReportTitle"]),
        Paragraph(_text(engagement.get("title")), styles["Heading1"]),
        Paragraph(
            f"Référence : {_text(engagement.get('reference'))} · "
            f"Version : {version_number}",
            styles["BodyText"],
        ),
        Spacer(1, 3 * mm),
        Paragraph(f"Empreinte SHA-256 : {_text(digest)}", styles["Meta"]),
        Paragraph(
            f"Généré à partir d’un instantané figé le {_text(snapshot.get('generated_at'))}.",
            styles["Meta"],
        ),
        Paragraph(
            "Document PDF de consultation issu d’une version approuvée. "
            "La signature électronique et le scellement qualifié ne sont pas fournis par cette génération.",
            styles["Meta"],
        ),
        Paragraph("1. Présentation de la mission", styles["SectionHeading"]),
    ]

    mission_fields = [
        ("Type d’audit", engagement.get("audit_type")),
        ("Statut de mission au moment du gel", engagement.get("status")),
        ("Objectifs", engagement.get("objectives")),
        ("Critères et référentiels", engagement.get("criteria")),
        ("Méthodologie", engagement.get("methodology")),
        ("Période prévue", f"{engagement.get('planned_start') or '—'} au {engagement.get('planned_end') or '—'}"),
    ]
    for label, value in mission_fields:
        story.append(Paragraph(f"<b>{_text(label)} :</b> {_text(value)}", styles["BodySmall"]))

    story.append(Paragraph("2. Synthèse", styles["SectionHeading"]))
    summary_rows = [
        ["Indicateur", "Valeur"],
        ["Constats", str(summary.get("findings_total", 0))],
        ["Constats critiques", str((summary.get("findings_by_severity") or {}).get("critical", 0))],
        ["Recommandations", str(summary.get("recommendations_total", 0))],
        ["Recommandations en retard", str(summary.get("overdue_recommendations", 0))],
        ["Preuves documentaires", str(summary.get("evidence_links_total", 0))],
    ]
    summary_table = Table(summary_rows, colWidths=[115 * mm, 35 * mm], repeatRows=1)
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#172033")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.extend([summary_table, Paragraph("3. Périmètre d’audit", styles["SectionHeading"])])

    scope_items = snapshot.get("scope_items") or []
    if not scope_items:
        story.append(_paragraph("Aucun élément de périmètre n’est enregistré.", styles["BodySmall"]))
    for item in scope_items:
        inclusion = "Inclus" if item.get("is_included") else "Exclu"
        story.append(Paragraph(
            f"<b>{_text(item.get('item_type'))} — {_text(inclusion)}</b>: "
            f"{_text(item.get('description'))}",
            styles["BodySmall"],
        ))
        if item.get("justification"):
            story.append(Paragraph(f"Justification : {_text(item.get('justification'))}", styles["Meta"]))

    story.append(Paragraph("4. Pièces justificatives", styles["SectionHeading"]))
    evidence_links = snapshot.get("evidence_links") or []
    if not evidence_links:
        story.append(_paragraph("Aucune pièce justificative n’est rattachée à la mission.", styles["BodySmall"]))
    for evidence in evidence_links:
        story.append(Paragraph(
            f"<b>{_text(evidence.get('document_title'))}</b> — {_text(evidence.get('filename'))}",
            styles["BodySmall"],
        ))
        story.append(Paragraph(
            f"Type : {_text(evidence.get('doc_type'))} · "
            f"État du rattachement : {_text(evidence.get('current_status'))}",
            styles["Meta"],
        ))
        story.append(Paragraph(f"Justification : {_text(evidence.get('rationale'))}", styles["BodySmall"]))
        story.append(Paragraph(f"SHA-256 du fichier : {_text(evidence.get('file_sha256'))}", styles["Meta"]))
        integrity_label = "Vérifiée" if evidence.get("document_integrity_valid") else "INVALIDE — preuve à contrôler"
        story.append(Paragraph(f"Intégrité binaire : {_text(integrity_label)}", styles["Meta"]))
        for event in evidence.get("events") or []:
            story.append(Paragraph(
                f"Historique — {_text(event.get('status'))} : {_text(event.get('comment'))}",
                styles["Meta"],
            ))

    story.append(Paragraph("5. Cycle de revue et d’approbation", styles["SectionHeading"]))
    if not approval_events:
        story.append(_paragraph("Aucun événement de revue n’est disponible.", styles["BodySmall"]))
    for review_event in approval_events or []:
        story.append(Paragraph(
            f"<b>{_text(review_event.get('status'))}</b> · "
            f"{_text(review_event.get('created_at'))} · "
            f"{_text(review_event.get('created_by'))}",
            styles["BodySmall"],
        ))
        story.append(Paragraph(_text(review_event.get("comment")), styles["Meta"]))

    story.append(Paragraph("6. Constats et réponses", styles["SectionHeading"]))
    findings = snapshot.get("findings") or []
    if not findings:
        story.append(_paragraph("Aucun constat n’est enregistré.", styles["BodySmall"]))
    for index, finding in enumerate(findings, start=1):
        story.append(Paragraph(
            f"4.{index} — {_text(finding.get('reference'))} : {_text(finding.get('title'))}",
            styles["SubHeading"],
        ))
        for label, key in [
            ("Gravité", "severity"), ("Critère", "criteria"),
            ("Condition constatée", "condition"), ("Cause", "cause"),
            ("Conséquence / risque", "consequence"),
        ]:
            if finding.get(key):
                story.append(Paragraph(f"<b>{_text(label)} :</b> {_text(finding.get(key))}", styles["BodySmall"]))
        for event in finding.get("events") or []:
            story.append(Paragraph(
                f"<b>Réponse — {_text(event.get('event_type'))} :</b> {_text(event.get('content'))}",
                styles["BodySmall"],
            ))
        for decision in finding.get("decisions") or []:
            story.append(Paragraph(
                f"<b>Décision indépendante — {_text(decision.get('decision'))} :</b> "
                f"{_text(decision.get('rationale'))}",
                styles["BodySmall"],
            ))
        for recommendation in finding.get("recommendations") or []:
            story.append(Paragraph(
                f"<b>Recommandation {_text(recommendation.get('reference'))} — "
                f"{_text(recommendation.get('title'))}</b>",
                styles["BodySmall"],
            ))
            story.append(Paragraph(
                f"Priorité : {_text(recommendation.get('priority'))} · "
                f"Échéance : {_text(recommendation.get('due_date'))} · "
                f"Responsable : {_text(recommendation.get('owner_id'))}",
                styles["Meta"],
            ))
            for event in recommendation.get("events") or []:
                story.append(Paragraph(
                    f"Suivi — {_text(event.get('status'))} : {_text(event.get('comment'))}",
                    styles["BodySmall"],
                ))

    def page_footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(18 * mm, 12 * mm, f"Rapport d’audit · Version {version_number}")
        canvas.drawRightString(192 * mm, 12 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        output, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=20 * mm,
        title=f"Rapport d'audit {engagement.get('reference', '')} v{version_number}",
        author="PGCC — Gouvernance, Risques et Conformité",
    )
    doc.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
    return output.getvalue()
