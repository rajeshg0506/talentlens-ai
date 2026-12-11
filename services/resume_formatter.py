"""ATS Resume Format Checker analyzing structure, readability, sections, tables, and images."""
import re


def check_resume_format(resume_details: dict, format_metadata: dict = None) -> dict:
    """
    Evaluate ATS-friendliness of a parsed resume across 9 formatting & structural checks:
    - Missing contact information
    - Missing professional summary
    - Missing skills section
    - Missing education section
    - Inconsistent headings
    - Unreadable text extraction
    - Excessive tables or unusual formatting
    - Images containing important text
    - Unusual section structures

    Returns normalized formatting_score (0-100), checks list, warnings, and recommendations.
    """
    text = (resume_details.get("resume_text") or "").strip()
    sections = resume_details.get("sections") or {}
    raw_headings = resume_details.get("raw_headings") or []
    meta = format_metadata or resume_details.get("format_metadata") or {}

    checks = []
    warnings = []
    recommendations = []

    words = text.split()
    word_count = len(words)

    # 1. Unreadable text extraction
    non_ascii_ratio = (
        sum(1 for ch in text if ord(ch) > 127) / max(1, len(text))
        if text else 1.0
    )
    if word_count < 30 or non_ascii_ratio > 0.25:
        checks.append({"check": "Text Readability", "status": "fail", "detail": f"Only {word_count} readable words extracted or high non-ASCII ratio ({non_ascii_ratio:.0%})."})
        warnings.append("Text extraction yielded very little readable text; the file may be an image scan or use unsupported encodings.")
        recommendations.append("Export your resume as a text-selectable PDF or standard DOCX file rather than a scanned image.")
    else:
        checks.append({"check": "Text Readability", "status": "pass", "detail": f"{word_count} readable words extracted cleanly."})

    # 2. Missing contact information
    missing_contact = []
    if not resume_details.get("candidate_name"):
        missing_contact.append("Name")
    if not resume_details.get("email"):
        missing_contact.append("Email")
    if not resume_details.get("phone"):
        missing_contact.append("Phone")

    if not missing_contact:
        checks.append({"check": "Contact Information", "status": "pass", "detail": "Name, email, and phone detected."})
    elif len(missing_contact) <= 1:
        checks.append({"check": "Contact Information", "status": "warning", "detail": f"Missing: {', '.join(missing_contact)}."})
        warnings.append(f"Contact header appears incomplete (missing {', '.join(missing_contact)}).")
        recommendations.append(f"Place your {', '.join(missing_contact)} in plain text at the top of the page (avoid headers/footers).")
    else:
        checks.append({"check": "Contact Information", "status": "fail", "detail": f"Missing: {', '.join(missing_contact)}."})
        warnings.append(f"Multiple contact fields missing ({', '.join(missing_contact)}).")
        recommendations.append("Include clear plain-text name, email, and phone number at the top of your resume.")

    # 3. Missing professional summary
    if sections.get("summary"):
        checks.append({"check": "Professional Summary", "status": "pass", "detail": "Summary / Objective section present."})
    else:
        checks.append({"check": "Professional Summary", "status": "warning", "detail": "No dedicated Professional Summary section detected."})
        warnings.append("Missing a dedicated 'Professional Summary' or 'Summary' heading.")
        recommendations.append("Add a concise 2-3 sentence 'Professional Summary' section near the top tailored to the target role.")

    # 4. Missing skills section
    if sections.get("skills"):
        checks.append({"check": "Skills Section", "status": "pass", "detail": "Dedicated Skills section present."})
    else:
        checks.append({"check": "Skills Section", "status": "warning", "detail": "No dedicated Skills section heading detected."})
        warnings.append("Missing a dedicated 'Technical Skills' or 'Skills' section.")
        recommendations.append("Add a clear 'Technical Skills' section with comma-separated skills for reliable ATS parsing.")

    # 5. Missing education section
    if sections.get("education") or resume_details.get("education"):
        checks.append({"check": "Education Section", "status": "pass", "detail": "Education information detected."})
    else:
        checks.append({"check": "Education Section", "status": "warning", "detail": "No Education section detected."})
        warnings.append("Missing an 'Education' section.")
        recommendations.append("Add an 'Education' section listing your degree, institution, and graduation year.")

    # 6. Inconsistent headings
    if len(raw_headings) >= 2:
        all_upper = sum(1 for h in raw_headings if h.isupper())
        title_case = sum(1 for h in raw_headings if h.istitle() or (h[0].isupper() and not h.isupper()))
        if all_upper > 0 and title_case > 0 and min(all_upper, title_case) >= 1 and len(raw_headings) >= 3 and (all_upper != len(raw_headings) and title_case != len(raw_headings)):
            checks.append({"check": "Heading Consistency", "status": "warning", "detail": f"Mixed heading styles detected ({', '.join(raw_headings[:5])})."})
            warnings.append("Section headings mix different capitalization styles (e.g., ALL CAPS and Title Case).")
            recommendations.append("Use consistent standard section headings (e.g., all Title Case or all UPPERCASE).")
        else:
            checks.append({"check": "Heading Consistency", "status": "pass", "detail": f"{len(raw_headings)} standard headings formatted consistently."})
    else:
        checks.append({"check": "Heading Consistency", "status": "warning", "detail": "Very few standard ATS headings detected."})
        warnings.append("Few standard section headings were recognized.")
        recommendations.append("Use standard ATS headings: Summary, Technical Skills, Work Experience, Projects, Education, Certifications.")

    # 7. Excessive tables or unusual formatting
    table_count = int(meta.get("table_count", 0))
    pipe_lines = sum(1 for ln in text.splitlines() if ln.count("|") >= 2)
    if table_count >= 3 or pipe_lines >= 6:
        checks.append({"check": "Tables & Layout", "status": "warning", "detail": f"Detected {table_count} table(s) and {pipe_lines} multi-column/pipe rows."})
        warnings.append("Excessive tables or multi-column layout detected, which some older ATS parsers scramble.")
        recommendations.append("Use a clean single-column layout without nested tables for experience or skills.")
    else:
        checks.append({"check": "Tables & Layout", "status": "pass", "detail": "Single-column friendly structure (minimal or no tables)."})

    # 8. Images containing important text
    image_count = int(meta.get("image_count", 0))
    if image_count > 0 and word_count < 150:
        checks.append({"check": "Embedded Images", "status": "fail", "detail": f"{image_count} image(s) detected alongside low extracted text ({word_count} words)."})
        warnings.append("Embedded images found with sparse text — critical resume text may be trapped inside images.")
        recommendations.append("Remove text-containing images/graphics and put all qualifications in real selectable text.")
    elif image_count > 0:
        checks.append({"check": "Embedded Images", "status": "warning", "detail": f"{image_count} embedded image(s)/icon(s) detected."})
        warnings.append("Resume contains embedded images or icons; ATS systems ignore image content.")
        recommendations.append("Avoid placing skill bars, icons, or contact details inside images.")
    else:
        checks.append({"check": "Embedded Images", "status": "pass", "detail": "No embedded images obstructing text parsing."})

    # 9. Unusual section structures / length
    has_exp = bool(sections.get("experience"))
    long_lines = sum(1 for ln in text.splitlines() if len(ln.strip()) > 160)
    if not has_exp and word_count < 100:
        checks.append({"check": "Section Structure", "status": "warning", "detail": "Missing Experience section and resume is very brief."})
        warnings.append("Unusual structure: Work Experience section not found and word count is low.")
        recommendations.append("Include a chronological Work Experience or Academic Projects section with bullet points.")
    elif word_count > 1800:
        checks.append({"check": "Section Structure", "status": "warning", "detail": f"Resume is lengthy ({word_count} words)."})
        warnings.append(f"Resume length ({word_count} words) may exceed typical 1-2 page ATS conciseness.")
        recommendations.append("Tighten descriptions to focus on role-relevant impact and achievements (typically 400-900 words).")
    else:
        checks.append({"check": "Section Structure", "status": "pass", "detail": f"Balanced section structure ({word_count} words)."})

    # Score calculation: pass = 100%, warning = 60%, fail = 10%
    score_map = {"pass": 100.0, "warning": 60.0, "fail": 10.0}
    formatting_score = round(sum(score_map[c["status"]] for c in checks) / max(1, len(checks)), 2)

    return {
        "formatting_score": formatting_score,
        "word_count": word_count,
        "checks": checks,
        "warnings": warnings,
        "recommendations": recommendations,
    }
