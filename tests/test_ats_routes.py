"""End-to-end Flask route tests for the 8-page ATS Resume Analyzer workflow."""
import io
import docx
import pymupdf
from app import create_app


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 56
    for line in text.splitlines():
        page.insert_text((48, y), line, fontsize=10.5)
        y += 16
    data = doc.tobytes()
    doc.close()
    return data


def _make_docx_bytes(lines: list[str]) -> bytes:
    document = docx.Document()
    for line in lines:
        document.add_paragraph(line)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def test_ats_full_8_page_applicant_flow(tmp_path):
    flask_app = create_app()
    flask_app.config["UPLOAD_FOLDER"] = str(tmp_path)

    with flask_app.test_client() as client:
        # 1. Home page
        assert client.get("/ats").status_code == 200
        assert client.get("/ats/home").status_code == 200

        # 2. Job Description Input
        assert client.get("/ats/job-input").status_code == 200
        jd_resp = client.post(
            "/ats/job-input",
            data={
                "job_title": "Python NLP Engineer",
                "company_name": "TalentLens Labs",
                "job_description": (
                    "Required: 2+ years experience with Python, Flask, MySQL, NLP, and Scikit-learn. "
                    "Preferred: Docker and AWS. Bachelor's Degree in Computer Science. "
                    "Responsibilities: Build REST APIs and document screening pipelines."
                ),
            },
            follow_redirects=True,
        )
        assert jd_resp.status_code == 200
        assert b"Review &amp; Confirm Extracted Keywords" in jd_resp.data

        # 3. Confirm/edit Extracted Keywords
        kw_resp = client.post(
            "/ats/keywords",
            data={
                "mandatory_keywords": "Python, Flask, MySQL, NLP, Scikit-learn",
                "preferred_keywords": "Docker, AWS",
                "technical_skills": "Python, Flask, MySQL, NLP, Scikit-learn, Docker, AWS",
                "soft_skills": "Communication",
                "tools_and_technologies": "Git, Docker",
                "industry_keywords": "rest api, nlp",
                "required_education": "Bachelor's Degree",
                "min_experience": "2",
                "responsibilities": "Build REST APIs\nBuild document screening pipelines",
            },
            follow_redirects=True,
        )
        assert kw_resp.status_code == 200
        assert b"Upload Your Resume" in kw_resp.data

        # 4a. Reject empty/invalid file format
        bad_resp = client.post(
            "/ats/upload",
            data={"resume": (io.BytesIO(b"plain text"), "bad.txt")},
            content_type="multipart/form-data",
        )
        assert bad_resp.status_code == 200
        assert b"Only PDF and DOCX" in bad_resp.data

        # 4b. Reject empty PDF
        empty_pdf = _make_pdf_bytes("")
        empty_resp = client.post(
            "/ats/upload",
            data={"resume": (io.BytesIO(empty_pdf), "empty.pdf")},
            content_type="multipart/form-data",
        )
        assert empty_resp.status_code == 200
        assert b"no readable text" in empty_resp.data

        # 4c. Upload valid PDF resume
        valid_pdf = _make_pdf_bytes(
            "Aarav Sharma\naarav@example.com | +91 98201-44556\n"
            "Summary\nPython & NLP engineer with 3 years experience.\n"
            "Technical Skills\nPython, Flask, MySQL, NLP, Scikit-learn, Git\n"
            "Work Experience\nEngineer at TechLabs (2021 - 2024)\n"
            "- Improved matching accuracy by 25%.\n"
            "Education\nB.Tech Computer Science\n"
        )
        up_resp = client.post(
            "/ats/upload",
            data={"resume": (io.BytesIO(valid_pdf), "aarav.pdf")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        assert up_resp.status_code == 200
        assert b"ATS Results Dashboard" in up_resp.data
        assert b"Estimated ATS Compatibility Score" in up_resp.data

        # 5. ATS Analysis page
        ana_resp = client.get("/ats/analysis")
        assert ana_resp.status_code == 200
        assert b"Keyword-by-Keyword Classification" in ana_resp.data

        # 7. Improvement Suggestions page
        sug_resp = client.get("/ats/suggestions")
        assert sug_resp.status_code == 200
        assert b"Section-Wise Analysis" in sug_resp.data
        assert b"ATS Resume Format Checker" in sug_resp.data

        # 8. Download Report page + PDF & CSV exports
        rep_page = client.get("/ats/report")
        assert rep_page.status_code == 200
        pdf_dl = client.get("/ats/report/pdf")
        assert pdf_dl.status_code == 200
        assert pdf_dl.data.startswith(b"%PDF-")

        csv_dl = client.get("/ats/report/csv")
        assert csv_dl.status_code == 200
        assert b"Estimated ATS Compatibility Score" in csv_dl.data

        # Also test DOCX upload path
        valid_docx = _make_docx_bytes([
            "Priya Nair",
            "priya@example.com",
            "Skills",
            "Python, Flask, SQL",
        ])
        docx_resp = client.post(
            "/ats/upload",
            data={"resume": (io.BytesIO(valid_docx), "priya.docx")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        assert docx_resp.status_code == 200
        assert b"ATS Results Dashboard" in docx_resp.data
