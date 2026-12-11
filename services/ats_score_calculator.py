"""Explainable ATS Compatibility Score Calculator and Resume Improvement Generator."""
import re
import numpy as np

from config import Config
from services.keyword_extractor import extract_action_verbs
from services.resume_formatter import check_resume_format
from services.resume_matcher import evaluate_experience_match
from services.semantic_matcher import compute_semantic_similarity
from services.skill_matcher import match_keywords_and_skills

_METRIC_PATTERN = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*%|\$\s*\d+|\b\d+\s*x\b|\b(?:reduced|improved|increased|accelerated|saved|cut|boosted|grew)\b[^.\n]{0,40}\d+)",
    re.IGNORECASE,
)


def _evaluate_ats_education(resume_edu_level: int | None, jd_edu_info: dict) -> float | None:
    """Compare candidate education level against JD education requirement."""
    req_level = (jd_edu_info or {}).get("level")
    if req_level is None or resume_edu_level is None:
        return None
    if resume_edu_level >= req_level:
        return 100.0
    if req_level - resume_edu_level == 1:
        return 60.0
    return 25.0


def generate_improvement_suggestions(
    analyzed_jd: dict,
    resume_details: dict,
    keyword_match: dict,
    format_report: dict,
) -> dict:
    """
    Generate honest, actionable resume improvement recommendations and
    section-wise feedback grounded strictly in JD requirements and parsed resume content.
    Never fabricates experience, skills, qualifications, or achievements.
    """
    resume_text = resume_details.get("resume_text") or ""
    sections = resume_details.get("sections") or {}
    missing_kws = keyword_match.get("missing_keywords") or []
    partial_kws = keyword_match.get("partially_matched_keywords") or []
    missing_tech = keyword_match.get("missing_technical_skills") or []

    general_suggestions = []

    if missing_tech:
        general_suggestions.append({
            "priority": "High",
            "title": "Address Missing Technical Requirements (Only If Genuinely Possessed)",
            "detail": (
                f"The job description emphasizes: {', '.join(missing_tech[:8])}. "
                "If you genuinely have hands-on experience with any of these technologies, add them to your Technical Skills section and describe real projects or roles where you used them."
            ),
        })

    if partial_kws:
        general_suggestions.append({
            "priority": "Medium",
            "title": "Use Exact Job-Description Terminology Alongside Abbreviations",
            "detail": (
                f"Detected synonym or partial matches for: {', '.join(partial_kws[:6])}. "
                "Many ATS keyword filters match exact phrases—include both the full standard term and the abbreviation (e.g., 'Machine Learning (ML)', 'Scikit-learn') where accurate."
            ),
        })

    has_metrics = bool(_METRIC_PATTERN.search(resume_text))
    if not has_metrics:
        general_suggestions.append({
            "priority": "High",
            "title": "Add Measurable Achievements to Existing Experience/Projects",
            "detail": (
                "No quantified impact metrics (percentages, time/cost savings, scale, or throughput numbers) were detected. "
                "Where accurate, quantify the real results of your work (e.g., latency reduced, accuracy achieved, users served)."
            ),
        })

    jd_verbs = analyzed_jd.get("action_verbs") or []
    res_verbs = set(extract_action_verbs(resume_text))
    missing_verbs = [v for v in jd_verbs if v not in res_verbs][:6]
    if missing_verbs:
        general_suggestions.append({
            "priority": "Low",
            "title": "Strengthen Action Verbs in Responsibility Bullets",
            "detail": (
                f"Consider using accurate action verbs aligned with the role's responsibilities, such as: {', '.join(missing_verbs)}."
            ),
        })

    for rec in (format_report.get("recommendations") or [])[:4]:
        general_suggestions.append({
            "priority": "Medium",
            "title": "ATS Formatting Improvement",
            "detail": rec,
        })

    # Section-wise analysis (6 required sections)
    section_analysis = []

    # 1. Professional Summary
    summary_text = resume_details.get("summary_text")
    if summary_text:
        summary_note = (
            "Professional Summary is present. Verify it highlights your actual target role title, years of relevant background, and core matching skills from the job description."
        )
        summary_status = "Good" if len(summary_text.split()) >= 20 else "Needs Improvement"
        if summary_status == "Needs Improvement":
            summary_note = "Your Summary is very brief. Expand it to 2-3 concise sentences summarizing your real experience and key domain skills."
    else:
        summary_status = "Missing"
        summary_note = (
            "No Professional Summary section was detected. Add a short 2-3 sentence summary at the top aligning your real background with "
            f"the '{analyzed_jd.get('job_title') or 'target'}' role."
        )
    section_analysis.append({"section": "Professional Summary", "status": summary_status, "feedback": summary_note})

    # 2. Technical Skills
    cand_skills = resume_details.get("technical_skills") or []
    if sections.get("skills") and cand_skills:
        skills_status = "Good" if not missing_tech else "Needs Improvement"
        skills_note = (
            f"Extracted {len(cand_skills)} technical skill(s). "
            + (f"Missing JD skills not detected in your resume: {', '.join(missing_tech[:6])} (add only those you genuinely know)." if missing_tech else "All detected JD technical skills are represented.")
        )
    else:
        skills_status = "Missing" if not sections.get("skills") else "Needs Improvement"
        skills_note = "Add a clearly labeled 'Technical Skills' section with comma-separated skills and tools you genuinely use so ATS parsers index them reliably."
    section_analysis.append({"section": "Technical Skills", "status": skills_status, "feedback": skills_note})

    # 3. Work Experience
    exp_lines = resume_details.get("experience_entries") or []
    exp_years = resume_details.get("experience_years")
    if exp_lines:
        exp_status = "Good" if has_metrics else "Needs Improvement"
        exp_note = (
            f"Work Experience section detected ({f'{exp_years:.1f} yrs parsed' if exp_years is not None else 'duration not explicitly parsed'}). "
            + ("Quantified outcomes found." if has_metrics else "Add truthful, measurable outcomes and highlight which required tools you actually used in each role.")
        )
    else:
        exp_status = "Missing"
        exp_note = "No dedicated 'Work Experience' section was detected. Include employment history or internships with clear dates (e.g., Jan 2022 - Present) and real responsibilities."
    section_analysis.append({"section": "Work Experience", "status": exp_status, "feedback": exp_note})

    # 4. Projects
    projects = resume_details.get("projects") or []
    if projects:
        proj_status = "Good" if len(projects) >= 2 else "Needs Improvement"
        proj_note = (
            f"Detected {len(projects)} project entry/entries. Ensure each project explicitly names the real technologies used and the outcome delivered."
        )
    else:
        proj_status = "Missing"
        proj_note = (
            "No 'Projects' section detected. If you have built real academic, open-source, or work projects using "
            f"{', '.join((analyzed_jd.get('technical_skills') or ['the target stack'])[:4])}, add a Projects section describing what you built."
        )
    section_analysis.append({"section": "Projects", "status": proj_status, "feedback": proj_note})

    # 5. Education
    edu_text = resume_details.get("education")
    if edu_text:
        edu_status = "Good"
        edu_note = f"Detected education: {edu_text}. Ensure degree name, field of study, institution, and completion year are written in plain text."
    else:
        edu_status = "Missing"
        edu_note = "No Education details detected. Add an 'Education' section listing your genuine degree/diploma, field, and institution."
    section_analysis.append({"section": "Education", "status": edu_status, "feedback": edu_note})

    # 6. Certifications
    certs = resume_details.get("certifications") or []
    if certs:
        cert_status = "Good"
        cert_note = f"Detected {len(certs)} certification(s). Verify certification names match standard industry titles."
    else:
        cert_status = "Optional / Not Detected"
        cert_note = "No Certifications section detected. If you hold relevant verified certifications, list them under a 'Certifications' heading."
    section_analysis.append({"section": "Certifications", "status": cert_status, "feedback": cert_note})

    return {
        "general_suggestions": general_suggestions,
        "section_analysis": section_analysis,
        "integrity_notice": (
            "Ethical Guidance: Only add skills, projects, metrics, or qualifications you genuinely possess. "
            "Never fabricate experience or stuff hidden keywords."
        ),
    }


def calculate_ats_analysis(
    analyzed_jd: dict,
    resume_details: dict,
    weights: dict[str, float] = None,
) -> dict:
    """
    Run the full explainable ATS compatibility pipeline:
    1. Keyword & technical skill classification (matched / partial / related / missing)
    2. Semantic similarity (Sentence Transformers or concept-expanded TF-IDF)
    3. Experience & education evaluation (unavailable-aware)
    4. Resume formatting evaluation
    5. Weighted Estimated ATS Compatibility Score + calculation explanation
    6. Actionable improvement recommendations & section-wise feedback
    """
    active_weights = dict(weights or Config.ATS_DEFAULT_WEIGHTS)

    keyword_match = match_keywords_and_skills(analyzed_jd, resume_details)

    job_combined = "\n".join(
        filter(
            None,
            [
                analyzed_jd.get("job_title"),
                analyzed_jd.get("job_description"),
                " ".join(analyzed_jd.get("mandatory_keywords") or []),
                " ".join(analyzed_jd.get("technical_skills") or []),
            ],
        )
    )
    semantic_res = compute_semantic_similarity(
        job_combined,
        resume_details.get("resume_text") or "",
        candidate_name=resume_details.get("candidate_name"),
    )

    exp_score = evaluate_experience_match(
        resume_details.get("experience_years"),
        (analyzed_jd.get("experience") or {}).get("min_years"),
    )
    edu_score = _evaluate_ats_education(
        resume_details.get("education_level"),
        analyzed_jd.get("education") or {},
    )
    format_report = check_resume_format(resume_details)

    component_scores = {
        "required_keywords": keyword_match.get("required_keyword_score"),
        "technical_skills": keyword_match.get("technical_skill_score"),
        "semantic_similarity": semantic_res.get("score"),
        "experience": exp_score,
        "education": edu_score,
        "formatting": format_report.get("formatting_score"),
    }

    labels = {
        "required_keywords": "Required Keyword Matching",
        "technical_skills": "Technical Skill Matching",
        "semantic_similarity": "Semantic Similarity",
        "experience": "Experience Matching",
        "education": "Education Matching",
        "formatting": "Resume Formatting",
    }

    unavailable_criteria = []
    available_weight_sum = 0.0
    for key, val in component_scores.items():
        w = max(0.0, float(active_weights.get(key, 0.0)))
        if val is None:
            unavailable_criteria.append(key)
        else:
            available_weight_sum += w

    score_breakdown = []
    final_score = 0.0
    for key in (
        "required_keywords",
        "technical_skills",
        "semantic_similarity",
        "experience",
        "education",
        "formatting",
    ):
        raw_val = component_scores[key]
        base_w = max(0.0, float(active_weights.get(key, 0.0)))
        if raw_val is None or available_weight_sum <= 0:
            eff_w = 0.0
            contrib = 0.0
            available = False
        else:
            eff_w = round((base_w / available_weight_sum) * 100.0, 2)
            contrib = round((float(raw_val) * base_w) / available_weight_sum, 2)
            final_score += contrib
            available = True

        score_breakdown.append({
            "key": key,
            "label": labels[key],
            "score": raw_val,
            "base_weight": base_w,
            "effective_weight": eff_w,
            "contribution": contrib,
            "available": available,
        })

    final_score = round(float(np.clip(final_score, 0.0, 100.0)), 2)

    suggestions = generate_improvement_suggestions(
        analyzed_jd,
        resume_details,
        keyword_match,
        format_report,
    )

    return {
        "score_label": "Estimated ATS Compatibility Score",
        "disclaimer": (
            "This is an estimated ATS compatibility score generated from transparent NLP, TF-IDF/semantic similarity, "
            "and formatting heuristics. It is not a guaranteed score from any commercial ATS platform and does not auto-reject applicants."
        ),
        "ats_score": final_score,
        "component_scores": component_scores,
        "score_breakdown": score_breakdown,
        "unavailable_criteria": unavailable_criteria,
        "semantic_backend": semantic_res.get("backend"),
        "tfidf_cosine_score": semantic_res.get("tfidf_cosine_score"),
        "keyword_match": keyword_match,
        "format_report": format_report,
        "suggestions": suggestions,
    }
