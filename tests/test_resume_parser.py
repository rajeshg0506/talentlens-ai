"""Unit tests for PDF/DOCX extraction, validation, and structured resume parsing."""
import io
import docx
import pymupdf
from werkzeug.datastructures import FileStorage

from services.resume_parser import (
    extract_email,
    extract_phone,
    extract_resume_details,
    extract_resume_text,
    save_validated_resume,
)


def _make_sample_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _make_sample_docx_bytes(lines: list[str]) -> bytes:
    document = docx.Document()
    for line in lines:
        document.add_paragraph(line)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def test_pdf_text_and_detail_extraction():
    sample_text = (
        "Aarav Patel\n"
        "aarav.patel@example.com | +91 98765-43210\n"
        "Summary\n"
        "Python Backend & ML Engineer with 4.5 years of experience.\n"
        "Technical Skills\n"
        "Python, Flask, MySQL, Scikit-learn, Pandas, NumPy, Docker, Git\n"
        "Work Experience\n"
        "Senior Engineer at NovaTech Solutions (Jan 2022 - Present)\n"
        "Education\n"
        "B.Tech in Computer Science, NIT Surat (2019)\n"
        "Certifications\n"
        "- AWS Certified Developer\n"
        "Projects\n"
        "- Resume Ranking Engine using TF-IDF\n"
    )
    pdf_bytes = _make_sample_pdf_bytes(sample_text)
    extracted = extract_resume_text(file_bytes=pdf_bytes, ext="pdf")
    details = extract_resume_details(extracted)

    assert details["candidate_name"] == "Aarav Patel"
    assert details["email"] == "aarav.patel@example.com"
    assert details["phone"] is not None and "98765" in details["phone"]
    assert details["experience_years"] == 4.5
    assert details["education_level"] == 2  # Bachelor's
    assert "Python" in details["technical_skills"]
    assert "Scikit-learn" in details["technical_skills"]
    assert len(details["previous_companies"]) >= 1
    assert any("AWS Certified" in c for c in details["certifications"])
    assert any("Resume Ranking" in p for p in details["projects"])


def test_docx_text_extraction():
    lines = [
        "Maya Lin",
        "maya.lin@example.org",
        "Experience",
        "Data Scientist at CloudScale Labs | 2020 - 2023",
        "Education",
        "Master of Science in Data Science",
        "Skills",
        "Python, NLP, TensorFlow, SQL, Pandas",
    ]
    docx_bytes = _make_sample_docx_bytes(lines)
    extracted = extract_resume_text(file_bytes=docx_bytes, ext="docx")
    details = extract_resume_details(extracted)

    assert details["candidate_name"] == "Maya Lin"
    assert details["email"] == "maya.lin@example.org"
    assert details["phone"] is None  # Must not invent missing phone
    assert details["experience_years"] >= 3.0
    assert details["education_level"] == 3  # Master's
    assert "NLP" in details["technical_skills"]


def test_missing_information_is_not_invented():
    minimal_text = "Skills: Python, SQL, Git"
    details = extract_resume_details(minimal_text)
    assert details["candidate_name"] is None
    assert details["email"] is None
    assert details["phone"] is None
    assert details["experience_years"] is None
    assert details["education"] is None
    assert details["education_level"] is None
    assert details["technical_skills"] == ["Python", "SQL", "Git"]


def test_regex_helpers_ignore_years():
    assert extract_email("Contact: jane.doe@company.co.uk for info") == "jane.doe@company.co.uk"
    assert extract_phone("Worked 2020-2024 on backend") is None
    assert extract_phone("Phone: (415) 555-0192") == "(415) 555-0192"


def test_file_validation_rejects_spoofed_and_oversized(tmp_path):
    fake_pdf = FileStorage(
        stream=io.BytesIO(b"not really a pdf"),
        filename="malicious.pdf",
    )
    res_fake = save_validated_resume(fake_pdf, str(tmp_path), max_bytes=1024 * 1024)
    assert not res_fake["ok"]

    bad_ext = FileStorage(
        stream=io.BytesIO(b"hello"),
        filename="resume.txt",
    )
    res_ext = save_validated_resume(bad_ext, str(tmp_path), max_bytes=1024 * 1024)
    assert not res_ext["ok"]

    pdf_bytes = _make_sample_pdf_bytes("Valid PDF Resume\nPython Developer")
    oversized = FileStorage(stream=io.BytesIO(pdf_bytes), filename="big.pdf")
    res_big = save_validated_resume(oversized, str(tmp_path), max_bytes=50)
    assert not res_big["ok"]
