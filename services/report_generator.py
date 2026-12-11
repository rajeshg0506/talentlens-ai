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


def generate_ats_csv_report(analysis: dict) -> bytes:
    """Generate a UTF-8 CSV keyword & component breakdown report for an ATS Resume Analysis."""
    output = io.StringIO()
    writer = csv.writer(output)

    jd = analysis.get("analyzed_jd") or {}
    resume = analysis.get("resume_details") or {}
    kw_match = analysis.get("keyword_match") or {}
    breakdown = analysis.get("score_breakdown") or []

    writer.writerow(["TalentLens AI — Estimated ATS Compatibility Report"])
    writer.writerow(["Score Type", analysis.get("score_label", "Estimated ATS Compatibility Score")])
    writer.writerow(["Estimated ATS Score", f"{float(analysis.get('ats_score', 0)):.2f} / 100"])
    writer.writerow(["Job Title", jd.get("job_title", "")])
    writer.writerow(["Company", jd.get("company_name") or "Not specified"])
    writer.writerow(["Candidate Name", resume.get("candidate_name") or "Not specified"])
    writer.writerow(["Candidate Email", resume.get("email") or "Not specified"])
    writer.writerow(["Candidate Phone", resume.get("phone") or "Not specified"])
    writer.writerow(["Semantic Engine", analysis.get("semantic_backend") or ""])
    writer.writerow(["Generated At", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow([])

    writer.writerow(["Component Breakdown", "Raw Score (%)", "Base Weight (%)", "Effective Weight (%)", "Points Contributed"])
    for item in breakdown:
        writer.writerow([
            item.get("label"),
            f"{item['score']:.2f}" if item.get("score") is not None else "Unavailable",
            f"{item.get('base_weight', 0):.1f}",
            f"{item.get('effective_weight', 0):.1f}",
            f"{item.get('contribution', 0):.2f}",
        ])
    writer.writerow([])

    writer.writerow(["Keyword / Skill", "JD Category", "Match Status", "Notes"])
    for detail in kw_match.get("match_details") or []:
        writer.writerow([
            detail.get("keyword", ""),
            detail.get("category", ""),
            detail.get("status", ""),
            detail.get("reason", ""),
        ])

    return output.getvalue().encode("utf-8-sig")


def generate_ats_pdf_report(analysis: dict) -> bytes:
    """Generate a downloadable PDF report for an ATS Resume Analysis."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.5 * inch,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "AtsTitle", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#1e293b"), spaceAfter=6
    )
    h2_style = ParagraphStyle(
        "AtsH2", parent=styles["Heading2"], fontSize=11.5, textColor=colors.HexColor("#4f46e5"), spaceBefore=10, spaceAfter=4
    )
    body_style = ParagraphStyle(
        "AtsBody", parent=styles["Normal"], fontSize=9, leading=12.5, textColor=colors.HexColor("#334155")
    )
    small_style = ParagraphStyle(
        "AtsSmall", parent=styles["Normal"], fontSize=8, leading=11, textColor=colors.HexColor("#64748b")
    )

    jd = analysis.get("analyzed_jd") or {}
    resume = analysis.get("resume_details") or {}
    kw_match = analysis.get("keyword_match") or {}
    suggestions = analysis.get("suggestions") or {}

    elements = []
    elements.append(Paragraph("ATS Resume Compatibility Analysis Report", title_style))
    elements.append(
        Paragraph(
            f"<b>Job Title:</b> {jd.get('job_title') or 'Target Role'} &nbsp;|&nbsp; "
            f"<b>Company:</b> {jd.get('company_name') or 'Not specified'} &nbsp;|&nbsp; "
            f"<b>Generated:</b> {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}",
            body_style,
        )
    )
    elements.append(
        Paragraph(
            f"<b>Candidate:</b> {resume.get('candidate_name') or 'Not specified'} &nbsp;|&nbsp; "
            f"<b>Email:</b> {resume.get('email') or 'Not specified'} &nbsp;|&nbsp; "
            f"<b>Phone:</b> {resume.get('phone') or 'Not specified'}",
            body_style,
        )
    )
    elements.append(Spacer(1, 8))
    elements.append(
        Paragraph(
            f"<b>Estimated ATS Compatibility Score:</b> <font size='13' color='#4f46e5'><b>{float(analysis.get('ats_score', 0)):.1f} / 100</b></font>",
            body_style,
        )
    )
    elements.append(Paragraph(analysis.get("disclaimer", ""), small_style))

    # Component scores table
    elements.append(Paragraph("Component Score Breakdown", h2_style))
    comp_rows = [["Criterion", "Score", "Base Weight", "Effective Weight", "Contribution"]]
    for item in analysis.get("score_breakdown") or []:
        comp_rows.append([
            item.get("label", ""),
            f"{item['score']:.1f}%" if item.get("score") is not None else "Unavailable",
            f"{item.get('base_weight', 0):.0f}%",
            f"{item.get('effective_weight', 0):.1f}%",
            f"{item.get('contribution', 0):.2f} pts",
        ])
    comp_tbl = Table(comp_rows, colWidths=[2.3 * inch, 1.1 * inch, 1.1 * inch, 1.3 * inch, 1.2 * inch])
    comp_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4f46e5")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    elements.append(comp_tbl)

    # Keyword summary
    elements.append(Paragraph("Extracted &amp; Matched Keywords", h2_style))
    elements.append(Paragraph(f"<b>Job Keywords (Mandatory):</b> {', '.join(jd.get('mandatory_keywords') or []) or 'None'}", body_style))
    elements.append(Paragraph(f"<b>Matched Keywords:</b> {', '.join(kw_match.get('matched_keywords') or []) or 'None'}", body_style))
    elements.append(Paragraph(f"<b>Partially Matched (Synonyms/Related):</b> {', '.join(kw_match.get('partially_matched_keywords') or []) or 'None'}", body_style))
    elements.append(Paragraph(f"<b>Missing Keywords:</b> {', '.join(kw_match.get('missing_keywords') or []) or 'None'}", body_style))

    # Improvement Recommendations
    elements.append(Paragraph("Actionable Improvement Recommendations", h2_style))
    for sug in suggestions.get("general_suggestions") or []:
        elements.append(Paragraph(f"&bull; <b>[{sug.get('priority', 'Info')}] {sug.get('title', '')}:</b> {sug.get('detail', '')}", body_style))

    elements.append(Paragraph("Section-Wise Resume Review", h2_style))
    for sec in suggestions.get("section_analysis") or []:
        elements.append(Paragraph(f"&bull; <b>{sec.get('section', '')} ({sec.get('status', '')}):</b> {sec.get('feedback', '')}", body_style))

    doc.build(elements)
    return buffer.getvalue()
