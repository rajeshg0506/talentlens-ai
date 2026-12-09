"""Unit tests for rule-based & NLP skill extractor."""
from services.skill_extractor import extract_skills, normalize_skill_name, parse_skill_list


def test_extract_skills_boundary_precision():
    text = (
        "Experienced in Python, C++, JavaScript, React, Flask, MySQL, and Scikit-learn. "
        "Built REST APIs and deployed with Docker on AWS."
    )
    skills = extract_skills(text)
    assert "Python" in skills
    assert "C++" in skills
    assert "JavaScript" in skills
    assert "React" in skills
    assert "Flask" in skills
    assert "MySQL" in skills
    assert "Scikit-learn" in skills
    assert "Docker" in skills
    assert "AWS" in skills
    # Ensure JavaScript does not falsely trigger Java, and React/CSS do not trigger R/C
    assert "Java" not in skills
    assert "C" not in skills
    assert "R" not in skills


def test_extract_skills_aliases():
    text = "Worked with sklearn, natural language processing, postgres, and amazon web services."
    skills = extract_skills(text)
    assert "Scikit-learn" in skills
    assert "NLP" in skills
    assert "PostgreSQL" in skills
    assert "AWS" in skills


def test_parse_skill_list_deduplicates_and_normalizes():
    parsed = parse_skill_list("python, Python3, sklearn, reactjs, CustomTool")
    assert parsed == ["Python", "Scikit-learn", "React", "CustomTool"]
    assert normalize_skill_name("tf") == "tf"
    assert normalize_skill_name("tensor flow") == "TensorFlow"


def test_extract_skills_empty_input():
    assert extract_skills("") == []
    assert extract_skills(None) == []
