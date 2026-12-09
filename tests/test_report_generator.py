"""Unit tests for CSV and PDF screening report generation."""
from services.report_generator import generate_csv_report, generate_pdf_report


def test_csv_and_pdf_report_generation():
    job = {
        "job_title": "Python ML Engineer",
        "company_name": "TalentLens Labs",
        "location": "Remote",
        "employment_type": "Full-time",
        "min_experience": 2.0,
        "required_education": "Bachelor's Degree",
        "required_skills": "Python, Flask, MySQL, Scikit-learn",
    }
    ranked = [
        {
            "candidate_name": "Aarav Sharma",
            "email": "aarav@example.com",
            "phone": "+91 98201-44556",
            "experience": 4.0,
            "education": "B.Tech CS",
            "similarity_score": 78.5,
            "skill_score": 100.0,
            "experience_score": 100.0,
            "education_score": 100.0,
            "final_score": 91.4,
            "matched_skills_list": ["Python", "Flask", "MySQL", "Scikit-learn"],
            "missing_skills_list": [],
            "preferred_matched_list": ["Docker"],
            "unavailable_criteria_list": [],
            "application_status": "Shortlisted",
        },
        {
            "candidate_name": None,
            "email": None,
            "phone": None,
            "experience": None,
            "education": None,
            "similarity_score": 45.0,
            "skill_score": 50.0,
            "experience_score": None,
            "education_score": None,
            "final_score": 47.33,
            "matched_skills_list": ["Python", "MySQL"],
            "missing_skills_list": ["Flask", "Scikit-learn"],
            "preferred_matched_list": [],
            "unavailable_criteria_list": ["experience", "education"],
            "application_status": "New",
        },
    ]

    csv_bytes = generate_csv_report(job, ranked)
    csv_text = csv_bytes.decode("utf-8-sig")
    assert "Python ML Engineer" in csv_text
    assert "Aarav Sharma" in csv_text
    assert "91.40" in csv_text
    assert "experience, education" in csv_text

    pdf_bytes = generate_pdf_report(job, ranked)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000
