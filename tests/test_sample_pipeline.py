"""Integration test verifying sample job description + sample PDF/DOCX resumes end-to-end."""
import os
from sample_data.generate_samples import generate_all
from services.report_generator import generate_csv_report, generate_pdf_report
from services.resume_matcher import match_candidates_to_job
from services.resume_parser import extract_resume_details, extract_resume_text


def test_sample_resumes_parse_rank_and_export(tmp_path):
    generate_all(str(tmp_path))

    job = {
        "job_title": "Python & Machine Learning Engineer",
        "company_name": "TalentLens Labs",
        "location": "Bengaluru / Hybrid",
        "employment_type": "Full-time",
        "min_experience": 2.0,
        "max_experience": 5.0,
        "required_education": "Bachelor's Degree",
        "required_skills": "Python, Flask, SQL, MySQL, Scikit-learn, NLP, Pandas, NumPy, Git",
        "preferred_skills": "Docker, AWS, TensorFlow, React",
        "job_description": (
            "We are looking for a Python & Machine Learning Engineer to design and deploy "
            "intelligent NLP and document-matching web applications using Flask, MySQL, "
            "Scikit-learn, Pandas, and NumPy."
        ),
    }

    files = [
        ("aarav_sharma_ml_engineer.pdf", "pdf"),
        ("priya_nair_backend_dev.docx", "docx"),
        ("rohan_verma_junior_analyst.pdf", "pdf"),
    ]

    candidates = []
    for idx, (fname, ext) in enumerate(files, start=1):
        fpath = os.path.join(tmp_path, fname)
        text = extract_resume_text(filepath=fpath, ext=ext)
        details = extract_resume_details(text)
        candidates.append({
            "candidate_id": idx,
            "candidate_name": details["candidate_name"],
            "email": details["email"],
            "phone": details["phone"],
            "resume_text": details["resume_text"],
            "extracted_skills": details["technical_skills"],
            "education": details["education"],
            "education_level": details["education_level"],
            "experience": details["experience_years"],
        })

    ranked = match_candidates_to_job(job, candidates)
    assert len(ranked) == 3
    # Aarav (4 yrs ML/NLP/Flask/MySQL) should rank #1 ahead of Priya (#2) and Rohan (#3)
    assert ranked[0]["candidate_id"] == 1
    assert ranked[0]["rank"] == 1
    assert ranked[1]["candidate_id"] == 2
    assert ranked[2]["candidate_id"] == 3
    assert ranked[0]["final_score"] > ranked[1]["final_score"] > ranked[2]["final_score"]

    # Hydrate for report generation
    cand_lookup = {c["candidate_id"]: c for c in candidates}
    report_rows = []
    for r in ranked:
        c = cand_lookup[r["candidate_id"]]
        report_rows.append({
            **r,
            **c,
            "matched_skills_list": r["matched_skills"],
            "missing_skills_list": r["missing_skills"],
            "preferred_matched_list": r["preferred_matched_skills"],
            "unavailable_criteria_list": r["unavailable_criteria"],
            "application_status": "New",
        })

    csv_out = generate_csv_report(job, report_rows)
    assert b"Aarav Sharma" in csv_out
    pdf_out = generate_pdf_report(job, report_rows)
    assert pdf_out.startswith(b"%PDF-")
