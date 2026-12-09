"""CSV and PDF screening report generation service."""
import csv
import datetime
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_csv_report(job: dict, ranked_applications: list[dict]) -> bytes:
    """Generate a UTF-8 CSV screening report for a job and return raw bytes."""
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["AI Resume Screening Report"])
    writer.writerow(["Job Title", job.get("job_title", "")])
    writer.writerow(["Company", job.get("company_name", "")])
    writer.writerow(["Location", job.get("location") or "Not specified"])
    writer.writerow(["Employment Type", job.get("employment_type") or ""])
    writer.writerow(["Minimum Experience (Years)", job.get("min_experience") if job.get("min_experience") is not None else "Not specified"])
    writer.writerow(["Required Education", job.get("required_education") or "Not specified"])
    writer.writerow(["Required Skills", job.get("required_skills") or ""])
    writer.writerow(["Total Resumes Processed", len(ranked_applications)])
    writer.writerow(["Generated At", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow([])

    writer.writerow([
        "Rank",
        "Candidate Name",
        "Email",
        "Phone",
        "Experience (Yrs)",
        "Education",
        "Similarity (%)",
        "Skill Score (%)",
        "Experience Score (%)",
        "Education Score (%)",
        "Final Match Score (%)",
        "Matched Skills",
        "Missing Required Skills",
        "Preferred Skills Matched",
        "Unavailable Criteria",
        "Application Status",
    ])

    for idx, app in enumerate(ranked_applications, start=1):
        writer.writerow([
            idx,
            app.get("candidate_name") or "Not specified",
            app.get("email") or "Not specified",
            app.get("phone") or "Not specified",
            f"{app['experience']:.1f}" if app.get("experience") is not None else "Unavailable",
            app.get("education") or "Unavailable",
            f"{app['similarity_score']:.2f}" if app.get("similarity_score") is not None else "Unavailable",
            f"{app['skill_score']:.2f}" if app.get("skill_score") is not None else "Unavailable",
            f"{app['experience_score']:.2f}" if app.get("experience_score") is not None else "Unavailable",
            f"{app['education_score']:.2f}" if app.get("education_score") is not None else "Unavailable",
            f"{app.get('final_score', 0):.2f}",
            ", ".join(app.get("matched_skills_list", [])),
            ", ".join(app.get("missing_skills_list", [])),
            ", ".join(app.get("preferred_matched_list", [])),
            ", ".join(app.get("unavailable_criteria_list", [])) or "None",
            app.get("application_status", "New"),
        ])

    return output.getvalue().encode("utf-8-sig")


def generate_pdf_report(job: dict, ranked_applications: list[dict]) -> bytes:
    """Generate a formatted landscape PDF screening report using ReportLab."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=0.45 * inch,
        rightMargin=0.45 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.45 * inch,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    cell_style = ParagraphStyle(
        "CellStyle",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
    )
    disclaimer_style = ParagraphStyle(
        "Disclaimer",
        parent=styles["Normal"],
        fontSize=8,
        textColor=colors.HexColor("#64748b"),
        spaceBefore=10,
    )

    elements = []
    elements.append(
        Paragraph(
            f"Candidate Screening Report: {job.get('job_title', 'Job')} — {job.get('company_name', '')}",
            title_style,
        )
    )
    meta_parts = [
        f"<b>Location:</b> {job.get('location') or 'Not specified'}",
        f"<b>Type:</b> {job.get('employment_type') or 'Full-time'}",
        f"<b>Min Experience:</b> {job.get('min_experience') if job.get('min_experience') is not None else 'N/A'} yrs",
        f"<b>Education:</b> {job.get('required_education') or 'Any'}",
        f"<b>Resumes Processed:</b> {len(ranked_applications)}",
        f"<b>Generated:</b> {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}",
    ]
    elements.append(Paragraph(" &nbsp;|&nbsp; ".join(meta_parts), subtitle_style))
    elements.append(
        Paragraph(
            f"<b>Required Skills:</b> {job.get('required_skills') or 'Derived from job description'}",
            subtitle_style,
        )
    )
    elements.append(Spacer(1, 6))

    headers = [
        "Rank",
        "Candidate",
        "Final Score",
        "Exp (Yrs)",
        "Matched Skills",
        "Missing Skills",
        "Status",
    ]
    table_data = [headers]

    for idx, app in enumerate(ranked_applications, start=1):
        name = app.get("candidate_name") or "Not specified"
        email = app.get("email") or "No email"
        cand_cell = Paragraph(f"<b>{name}</b><br/>{email}", cell_style)
        exp_str = f"{app['experience']:.1f} yrs" if app.get("experience") is not None else "Unavailable"
        matched_str = ", ".join(app.get("matched_skills_list", [])) or "None"
        missing_str = ", ".join(app.get("missing_skills_list", [])) or "None"
        table_data.append([
            str(idx),
            cand_cell,
            f"{float(app.get('final_score', 0)):.1f}%",
            exp_str,
            Paragraph(matched_str, cell_style),
            Paragraph(missing_str, cell_style),
            app.get("application_status", "New"),
        ])

    if len(table_data) == 1:
        table_data.append(["-", Paragraph("No candidates screened yet for this job.", cell_style), "-", "-", "-", "-", "-"])

    col_widths = [0.45 * inch, 1.9 * inch, 0.85 * inch, 0.8 * inch, 2.5 * inch, 2.3 * inch, 1.15 * inch]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4f46e5")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("ALIGN", (0, 0), (0, -1), "CENTER"),
            ("ALIGN", (2, 1), (3, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    elements.append(table)
    elements.append(
        Paragraph(
            "Note: Scores are machine-learning assisted indicators (TF-IDF cosine similarity, skill overlap, experience, and education). Final hiring decisions rest solely with human recruiters.",
            disclaimer_style,
        )
    )

    doc.build(elements)
    return buffer.getvalue()
