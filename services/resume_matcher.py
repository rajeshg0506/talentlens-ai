"""High-level resume matching and candidate ranking pipeline."""
import re
from config import Config
from models.matching_engine import calculate_weighted_score, compute_tfidf_cosine_similarity
from services.resume_parser import DEGREE_LEVELS, extract_education
from services.skill_extractor import extract_skills, parse_skill_list


def parse_education_requirement(required_education: str | None) -> int | None:
    """Map a job's required_education text into a degree hierarchy level (0-4), or None if unspecified/any."""
    if not required_education:
        return None
    cleaned = required_education.strip().lower()
    if not cleaned or cleaned in {"any", "none", "not required", "not specified", "n/a"}:
        return None
    for level_rank, _, patterns in DEGREE_LEVELS:
        if any(re.search(pat, cleaned, re.IGNORECASE) for pat in patterns):
            return level_rank
    return None


def evaluate_skill_match(
    required_skills: list[str],
    preferred_skills: list[str],
    candidate_skills: list[str],
) -> dict:
    """
    Compare candidate skills against job required and preferred skills.
    Returns matched/missing lists, required skill score (0-100 or None),
    and overall skill match percentage.
    """
    cand_map = {s.lower(): s for s in candidate_skills}

    matched_required = [s for s in required_skills if s.lower() in cand_map]
    missing_required = [s for s in required_skills if s.lower() not in cand_map]
    preferred_matched = [s for s in preferred_skills if s.lower() in cand_map]

    if required_skills:
        skill_score = round((len(matched_required) / len(required_skills)) * 100.0, 2)
    else:
        skill_score = None

    total_target = len(required_skills) + len(preferred_skills)
    if total_target > 0:
        # Deduplicate overlap if a skill appeared in both lists
        all_target = {s.lower() for s in required_skills} | {s.lower() for s in preferred_skills}
        all_matched = {s.lower() for s in matched_required} | {s.lower() for s in preferred_matched}
        overall_skill_pct = round((len(all_matched) / len(all_target)) * 100.0, 2)
    else:
        overall_skill_pct = None

    return {
        "matched_skills": matched_required,
        "missing_skills": missing_required,
        "preferred_matched_skills": preferred_matched,
        "skill_score": skill_score,
        "overall_skill_percentage": overall_skill_pct,
    }


def evaluate_experience_match(
    candidate_experience: float | None,
    min_experience: float | None,
) -> float | None:
    """
    Compare candidate years of experience against job minimum experience.
    Returns None if either value is missing so the criterion is marked unavailable.
    """
    if candidate_experience is None or min_experience is None:
        return None
    min_exp = float(min_experience)
    cand_exp = float(candidate_experience)
    if min_exp <= 0:
        return 100.0
    if cand_exp >= min_exp:
        return 100.0
    return round(max(0.0, (cand_exp / min_exp) * 100.0), 2)


def evaluate_education_match(
    candidate_education_text: str | None,
    candidate_education_level: int | None,
    required_education: str | None,
) -> float | None:
    """
    Compare candidate education level against job requirement.
    Returns None if job has no education requirement or candidate education is missing.
    """
    job_level = parse_education_requirement(required_education)
    if job_level is None:
        return None

    cand_level = candidate_education_level
    if cand_level is None and candidate_education_text:
        cand_level = extract_education(candidate_education_text).get("level")
    if cand_level is None:
        return None

    if cand_level >= job_level:
        return 100.0
    if job_level - cand_level == 1:
        return 60.0
    return 25.0


def build_job_matching_context(job: dict) -> dict:
    """Prepare normalized job description text and required/preferred skill lists."""
    req_skills = parse_skill_list(job.get("required_skills", ""))
    if not req_skills and job.get("job_description"):
        req_skills = extract_skills(job["job_description"])

    pref_skills = parse_skill_list(job.get("preferred_skills", ""))
    # Remove any preferred skill already listed in required_skills
    req_lower = {s.lower() for s in req_skills}
    pref_skills = [s for s in pref_skills if s.lower() not in req_lower]

    combined_text = " ".join(
        filter(
            None,
            [
                job.get("job_title", ""),
                job.get("job_description", ""),
                " ".join(req_skills),
                " ".join(pref_skills),
                job.get("required_education", ""),
            ],
        )
    )
    return {
        "job_text": combined_text,
        "required_skills": req_skills,
        "preferred_skills": pref_skills,
        "min_experience": job.get("min_experience"),
        "required_education": job.get("required_education"),
    }


def match_candidates_to_job(
    job: dict,
    candidates: list[dict],
    weights: dict[str, float] = None,
) -> list[dict]:
    """
    Run the full ML matching pipeline for a list of candidates against one job,
    returning scored and ranked match dicts sorted by final_score descending.
    """
    if not candidates:
        return []

    active_weights = weights or Config.DEFAULT_WEIGHTS
    ctx = build_job_matching_context(job)

    resume_texts = [c.get("resume_text", "") for c in candidates]
    candidate_names = [c.get("candidate_name") for c in candidates]
    sim_scores = compute_tfidf_cosine_similarity(
        ctx["job_text"],
        resume_texts,
        candidate_names=candidate_names,
    )

    results = []
    for cand, sim_score in zip(candidates, sim_scores):
        raw_cand_skills = cand.get("extracted_skills") or cand.get("technical_skills") or []
        if isinstance(raw_cand_skills, str):
            cand_skills = parse_skill_list(raw_cand_skills)
        else:
            cand_skills = list(raw_cand_skills)
        if not cand_skills and cand.get("resume_text"):
            cand_skills = extract_skills(cand["resume_text"])

        skill_eval = evaluate_skill_match(
            ctx["required_skills"],
            ctx["preferred_skills"],
            cand_skills,
        )
        exp_val = cand.get("experience")
        if exp_val is None:
            exp_val = cand.get("experience_years")
        exp_score = evaluate_experience_match(exp_val, ctx["min_experience"])

        edu_score = evaluate_education_match(
            cand.get("education"),
            cand.get("education_level"),
            ctx["required_education"],
        )

        component_scores = {
            "similarity": sim_score,
            "skills": skill_eval["skill_score"],
            "experience": exp_score,
            "education": edu_score,
        }
        final_score, unavailable, effective_weights = calculate_weighted_score(
            component_scores,
            active_weights,
        )

        results.append({
            "candidate_id": cand.get("candidate_id"),
            "similarity_score": sim_score,
            "skill_score": skill_eval["skill_score"],
            "experience_score": exp_score,
            "education_score": edu_score,
            "final_score": final_score,
            "matched_skills": skill_eval["matched_skills"],
            "missing_skills": skill_eval["missing_skills"],
            "preferred_matched_skills": skill_eval["preferred_matched_skills"],
            "overall_skill_percentage": skill_eval["overall_skill_percentage"],
            "unavailable_criteria": unavailable,
            "effective_weights": effective_weights,
        })

    results.sort(key=lambda r: r["final_score"], reverse=True)
    for idx, item in enumerate(results, start=1):
        item["rank"] = idx

    return results
