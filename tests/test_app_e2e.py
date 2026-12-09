"""End-to-end integration tests covering Flask routes, MySQL persistence, ML pipeline, and reports."""
import io
import os
import docx
import pymupdf
import pytest

from app import create_app
from config import TestConfig
from database.db_connection import check_db_health, get_db_connection, init_database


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


def _mysql_available() -> bool:
    try:
        with get_db_connection(TestConfig, include_database=False) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def test_client(tmp_path_factory):
    if not _mysql_available():
        pytest.skip("MySQL server is not reachable with current credentials.")

    prev_db = os.environ.get("MYSQL_DATABASE")
    os.environ["MYSQL_DATABASE"] = TestConfig.MYSQL_DATABASE

    TestConfig.UPLOAD_FOLDER = str(tmp_path_factory.mktemp("uploads"))
    init_database(config_obj=TestConfig)

    # Ensure clean test tables
    with get_db_connection(TestConfig) as conn:
        with conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS = 0")
            for tbl in (
                "application_status_history",
                "applications",
                "candidates",
                "jobs",
                "recruiter_settings",
                "recruiters",
            ):
                cur.execute(f"TRUNCATE TABLE {tbl}")
            cur.execute("SET FOREIGN_KEY_CHECKS = 1")

    flask_app = create_app(TestConfig)
    with flask_app.test_client() as client:
        yield client

    if prev_db is None:
        os.environ.pop("MYSQL_DATABASE", None)
    else:
        os.environ["MYSQL_DATABASE"] = prev_db


def test_full_recruitment_workflow(test_client):
    # 1. Protected dashboard redirects when unauthenticated
    resp = test_client.get("/dashboard")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    # 2. Recruiter registration
    reg_resp = test_client.post(
        "/register",
        data={
            "name": "Test Recruiter",
            "email": "recruiter@example.com",
            "password": "securepassword123",
            "confirm_password": "securepassword123",
        },
        follow_redirects=True,
    )
    assert reg_resp.status_code == 200
    assert b"Registration successful" in reg_resp.data

    # 3. Recruiter login
    login_resp = test_client.post(
        "/login",
        data={"email": "recruiter@example.com", "password": "securepassword123"},
        follow_redirects=True,
    )
    assert login_resp.status_code == 200
    assert b"Welcome back" in login_resp.data

    # 4. Create job opening
    job_resp = test_client.post(
        "/jobs/create",
        data={
            "job_title": "Senior Python ML Engineer",
            "company_name": "TechCorp",
            "location": "Remote",
            "employment_type": "Full-time",
            "min_experience": "2",
            "max_experience": "6",
            "required_education": "Bachelor's Degree",
            "required_skills": "Python, Flask, MySQL, Scikit-learn, NLP, Pandas",
            "preferred_skills": "Docker, AWS",
            "job_description": "Build production NLP and resume ranking systems using Python, Flask, MySQL, Scikit-learn, and Pandas.",
        },
        follow_redirects=True,
    )
    assert job_resp.status_code == 200
    assert b"Senior Python ML Engineer" in job_resp.data

    # Find created job_id
    with get_db_connection(TestConfig) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT job_id FROM jobs ORDER BY job_id DESC LIMIT 1")
            job_id = cur.fetchone()["job_id"]

    # 5. Upload multiple resumes (PDF + DOCX + invalid spoofed file)
    pdf_strong = _make_pdf_bytes(
        "Alice Strong\nalice@example.com | +1 415-555-0101\n"
        "Experience: 4 years\n"
        "Senior Engineer at AlphaTech Labs (2021 - Present)\n"
        "Skills: Python, Flask, MySQL, Scikit-learn, NLP, Pandas, Docker, AWS\n"
        "Education: B.Tech Computer Science\n"
    )
    docx_mid = _make_docx_bytes([
        "Bob Mid",
        "bob@example.com",
        "Experience: 1.5 years",
        "Skills: Python, SQL, HTML, CSS",
        "Education: B.Sc Information Technology",
    ])
    fake_pdf = b"not a real pdf"

    upload_resp = test_client.post(
        "/api/upload-resumes",
        data={
            "job_id": str(job_id),
            "resumes": [
                (io.BytesIO(pdf_strong), "alice_strong.pdf"),
                (io.BytesIO(docx_mid), "bob_mid.docx"),
                (io.BytesIO(fake_pdf), "spoofed.pdf"),
            ],
        },
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 200
    payload = upload_resp.get_json()
    assert payload["ok"] is True
    assert payload["summary"]["success"] == 2
    assert payload["summary"]["error"] == 1

    # 6. Duplicate upload check
    dup_resp = test_client.post(
        "/api/upload-resumes",
        data={
            "job_id": str(job_id),
            "resumes": [(io.BytesIO(pdf_strong), "alice_strong.pdf")],
        },
        content_type="multipart/form-data",
    )
    assert dup_resp.get_json()["summary"]["duplicate"] == 1

    # 7. Screening results & ranking order
    results_resp = test_client.get(f"/results?job_id={job_id}")
    assert results_resp.status_code == 200
    html = results_resp.data.decode("utf-8")
    assert "Alice Strong" in html
    assert "Bob Mid" in html
    assert html.index("Alice Strong") < html.index("Bob Mid")

    # Fetch application IDs
    with get_db_connection(TestConfig) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT application_id FROM applications WHERE job_id = %s ORDER BY final_score DESC",
                (job_id,),
            )
            app_ids = [r["application_id"] for r in cur.fetchall()]
    assert len(app_ids) == 2

    # 8. Candidate profile & status update + history
    status_resp = test_client.post(
        f"/candidates/{app_ids[0]}/status",
        json={"status": "Shortlisted"},
    )
    assert status_resp.status_code == 200
    assert status_resp.get_json()["new_status"] == "Shortlisted"

    profile_resp = test_client.get(f"/candidates/{app_ids[0]}")
    assert profile_resp.status_code == 200
    assert b"Shortlisted" in profile_resp.data

    # 9. Candidate comparison
    cmp_resp = test_client.get(f"/compare?job_id={job_id}&ids={app_ids[0]},{app_ids[1]}")
    assert cmp_resp.status_code == 200
    assert b"Alice Strong" in cmp_resp.data
    assert b"Bob Mid" in cmp_resp.data

    # 10. CSV & PDF Report downloads
    csv_resp = test_client.get(f"/reports/{job_id}/csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.content_type
    assert b"Alice Strong" in csv_resp.data

    pdf_resp = test_client.get(f"/reports/{job_id}/pdf")
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp.content_type
    assert pdf_resp.data.startswith(b"%PDF-")

    # 11. Settings & dynamic re-scoring
    settings_resp = test_client.post(
        "/settings",
        data={
            "action": "weights",
            "similarity_weight": "50",
            "skill_weight": "30",
            "experience_weight": "10",
            "education_weight": "10",
            "rescore_all": "1",
        },
        follow_redirects=True,
    )
    assert settings_resp.status_code == 200
    assert b"re-scored" in settings_resp.data

    # 12. Delete candidate & logout
    del_resp = test_client.post(f"/candidates/{app_ids[1]}/delete", follow_redirects=True)
    assert del_resp.status_code == 200
    logout_resp = test_client.get("/logout", follow_redirects=True)
    assert logout_resp.status_code == 200
    assert b"logged out" in logout_resp.data
