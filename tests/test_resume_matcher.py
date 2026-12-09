"""Unit tests for TF-IDF vectorization, cosine similarity, and weighted ranking."""
from models.matching_engine import calculate_weighted_score, compute_tfidf_cosine_similarity
from services.resume_matcher import match_candidates_to_job
from services.text_preprocessing import preprocess_text


def test_text_preprocessing_normalizes_and_strips_pii():
    raw = "John Doe john.doe@example.com +1 555-123-4567 Built C++ & Python ML pipelines!"
    cleaned = preprocess_text(raw, candidate_name="John Doe")
    assert "example" not in cleaned
    assert "555" not in cleaned
    assert "john" not in cleaned
    assert "cpp" in cleaned
    assert "python" in cleaned


def test_tfidf_cosine_similarity_ranking_order():
    job_desc = (
        "Looking for a Python Flask MySQL Machine Learning engineer with Scikit-learn, "
        "Pandas, NumPy, and NLP experience."
    )
    strong_resume = (
        "Python developer specializing in Flask web apps, MySQL databases, Machine Learning, "
        "NLP text processing, Scikit-learn, Pandas, and NumPy."
    )
    weak_resume = (
        "Graphic designer experienced in Adobe Photoshop, Illustrator, branding, "
        "print layout, and typography."
    )

    scores = compute_tfidf_cosine_similarity(job_desc, [weak_resume, strong_resume])
    assert scores[1] is not None and scores[0] is not None
    assert scores[1] > scores[0]
    assert 0.0 <= scores[0] <= 100.0
    assert 0.0 <= scores[1] <= 100.0


def test_weighted_score_excludes_unavailable_criteria():
    weights = {"similarity": 40, "skills": 35, "experience": 15, "education": 10}
    # Experience & education unavailable; similarity=80, skills=100
    # Normalized: (80*40 + 100*35) / (40+35) = 6700 / 75 = 89.33
    final_score, unavailable, effective = calculate_weighted_score(
        {"similarity": 80.0, "skills": 100.0, "experience": None, "education": None},
        weights,
    )
    assert unavailable == ["experience", "education"]
    assert final_score == 89.33
    assert effective["experience"] == 0.0
    assert effective["education"] == 0.0


def test_match_candidates_to_job_end_to_end():
    job = {
        "job_title": "AI / Python Engineer",
        "job_description": "Build NLP pipelines with Python, Flask, MySQL, Scikit-learn, and Pandas.",
        "required_skills": "Python, Flask, MySQL, Scikit-learn, Pandas",
        "preferred_skills": "Docker, AWS",
        "min_experience": 3.0,
        "required_education": "Bachelor's Degree",
    }

    cand_strong = {
        "candidate_id": 1,
        "candidate_name": "Strong Match",
        "resume_text": (
            "Python Flask MySQL Scikit-learn Pandas Docker AWS engineer with 4 years experience "
            "building NLP pipelines and REST APIs. B.Tech Computer Science."
        ),
        "extracted_skills": ["Python", "Flask", "MySQL", "Scikit-learn", "Pandas", "Docker", "AWS"],
        "education": "B.Tech Computer Science",
        "experience": 4.0,
    }
    cand_partial = {
        "candidate_id": 2,
        "candidate_name": "Missing Info Candidate",
        "resume_text": "Python and Flask developer building web dashboards and REST APIs.",
        "extracted_skills": ["Python", "Flask"],
        "education": None,
        "experience": None,
    }

    ranked = match_candidates_to_job(job, [cand_partial, cand_strong])
    assert len(ranked) == 2
    assert ranked[0]["candidate_id"] == 1
    assert ranked[0]["rank"] == 1
    assert ranked[0]["skill_score"] == 100.0
    assert ranked[0]["experience_score"] == 100.0
    assert ranked[0]["education_score"] == 100.0
    assert ranked[0]["unavailable_criteria"] == []

    assert ranked[1]["candidate_id"] == 2
    assert ranked[1]["rank"] == 2
    assert "MySQL" in ranked[1]["missing_skills"]
    assert "experience" in ranked[1]["unavailable_criteria"]
    assert "education" in ranked[1]["unavailable_criteria"]
