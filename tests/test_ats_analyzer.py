"""Comprehensive unit tests for ATS Resume Analyzer modules (Module 11)."""
from services.ats_score_calculator import calculate_ats_analysis
from services.job_description_analyzer import analyze_job_description, apply_user_keyword_edits
from services.report_generator import generate_ats_csv_report, generate_ats_pdf_report
from services.resume_formatter import check_resume_format
from services.resume_parser import extract_resume_details


def test_jd_analyzer_groups_and_edits():
    jd_text = (
        "Required: 3+ years of experience with Python, Flask, MySQL, and Machine Learning.\n"
        "Must have strong Communication and Problem Solving skills.\n"
        "Preferred: Docker, AWS, and TensorFlow are nice to have.\n"
        "Education: Bachelor's Degree in Computer Science.\n"
        "Responsibilities:\n"
        "- Design and deploy scalable REST APIs.\n"
        "- Build NLP keyword matching pipelines.\n"
    )
    analyzed = analyze_job_description(jd_text, job_title="Backend ML Engineer", company_name="Acme AI")
    assert "Python" in analyzed["mandatory_keywords"]
    assert "Flask" in analyzed["mandatory_keywords"]
    assert "Docker" in analyzed["preferred_keywords"]
    assert "Communication" in analyzed["soft_skills"]
    assert analyzed["experience"]["min_years"] == 3.0
    assert analyzed["education"]["level"] == 2
    assert len(analyzed["responsibilities"]) >= 2
    assert "design" in analyzed["action_verbs"]

    edited = apply_user_keyword_edits(
        analyzed,
        {
            "mandatory_keywords": "Python, Flask, PostgreSQL",
            "preferred_keywords": "Docker",
            "technical_skills": "Python, Flask, PostgreSQL, Docker",
            "soft_skills": "Communication",
            "tools_and_technologies": "Git, Docker",
            "industry_keywords": "nlp, rest api",
            "required_education": "Master's Degree",
            "min_experience": "4",
        },
    )
    assert edited["mandatory_keywords"] == ["Python", "Flask", "PostgreSQL"]
    assert edited["education"]["level"] == 3
    assert edited["experience"]["min_years"] == 4.0


def test_exact_synonym_related_missing_and_context_guards():
    jd = analyze_job_description(
        "Required: Python, Machine Learning, Scikit-learn, PostgreSQL, Docker, Kubernetes. "
        "Responsibilities: Build ML pipelines and REST APIs.",
        job_title="ML Engineer",
    )
    resume_text = (
        "Neha Kapoor\nneha@example.com | +91 98111-22334\n"
        "Summary\nBackend engineer skilled in ML and Python.\n"
        "Technical Skills\nPython, ML, sklearn, MySQL, Monty Python fan\n"
        "Work Experience\nEngineer at CloudLabs (2021 - Present)\n"
        "- Built predictive models using sklearn and reduced latency by 35%.\n"
        "- Note: no experience in Docker yet.\n"
        "Education\nB.Tech in Computer Science\n"
    )
    details = extract_resume_details(resume_text)
    analysis = calculate_ats_analysis(jd, details)
    kw = analysis["keyword_match"]

    assert "Python" in kw["matched_keywords"]
    # 'ML' and 'sklearn' are synonym matches -> categorized as partially matched
    assert "Machine Learning" in kw["partially_matched_keywords"]
    assert "Scikit-learn" in kw["partially_matched_keywords"]
    # 'Docker' was negated ('no experience in Docker') so must be missing!
    assert "Docker" in kw["missing_keywords"]
    assert "Kubernetes" in kw["missing_keywords"]
    # 'PostgreSQL' missing, but 'MySQL' is related
    assert "PostgreSQL" in kw["missing_keywords"]
    assert "MySQL" in kw["related_keywords"]


def test_different_job_descriptions_produce_distinct_scores():
    resume_text = (
        "Alex Rivera\nalex@example.com | 415-555-0199\n"
        "Summary\nSenior Python and Machine Learning Engineer with 5 years of experience.\n"
        "Technical Skills\nPython, Flask, MySQL, Scikit-learn, NLP, Pandas, NumPy, Git\n"
        "Work Experience\nML Engineer at DataCore Inc (2020 - Present)\n"
        "- Improved search relevance by 28% using TF-IDF and Python.\n"
        "Education\nMaster of Science in Computer Science\n"
    )
    details = extract_resume_details(resume_text)

    ml_jd = analyze_job_description(
        "Need Python, Flask, MySQL, Scikit-learn, NLP, Pandas, NumPy with 3+ years experience and Master's degree.",
        job_title="Python ML Engineer",
    )
    frontend_jd = analyze_job_description(
        "Need React, TypeScript, Angular, CSS, HTML, GraphQL, Vue.js with 3+ years frontend UI experience.",
        job_title="Frontend UI Engineer",
    )

    ml_res = calculate_ats_analysis(ml_jd, details)
    fe_res = calculate_ats_analysis(frontend_jd, details)
    assert ml_res["ats_score"] > fe_res["ats_score"]
    assert ml_res["ats_score"] > 70.0
    assert fe_res["ats_score"] < 40.0


def test_unavailable_criteria_and_format_checker():
    jd = analyze_job_description(
        "Looking for Python and SQL developer.",
        job_title="Python Developer",
    )
    minimal_resume = "Python, SQL, Flask developer."
    details = extract_resume_details(minimal_resume, format_metadata={"image_count": 1, "table_count": 4})
    analysis = calculate_ats_analysis(jd, details)

    assert "experience" in analysis["unavailable_criteria"]
    assert "education" in analysis["unavailable_criteria"]
    fmt = analysis["format_report"]
    assert fmt["formatting_score"] < 70.0
    assert len(fmt["warnings"]) >= 3

    sec_names = [s["section"] for s in analysis["suggestions"]["section_analysis"]]
    assert sec_names == [
        "Professional Summary",
        "Technical Skills",
        "Work Experience",
        "Projects",
        "Education",
        "Certifications",
    ]


def test_ats_pdf_and_csv_report_generation():
    jd = analyze_job_description("Required: Python, Flask, MySQL, 2+ years experience, Bachelor's degree.", job_title="Backend Engineer")
    details = extract_resume_details(
        "Sam Lee\nsam@example.com | 555-234-5678\nSummary\nBackend engineer.\nSkills\nPython, Flask, MySQL\nExperience\n2021 - 2024\nEducation\nB.Tech CS"
    )
    analysis = calculate_ats_analysis(jd, details)
    analysis["analyzed_jd"] = jd
    analysis["resume_details"] = details

    pdf_bytes = generate_ats_pdf_report(analysis)
    csv_bytes = generate_ats_csv_report(analysis)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000
    csv_text = csv_bytes.decode("utf-8-sig")
    assert "Estimated ATS Compatibility Score" in csv_text
    assert "Backend Engineer" in csv_text
