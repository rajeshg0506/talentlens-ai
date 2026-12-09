"""Database-backed screening orchestration and serialization helpers."""
import json
import os
from config import Config
from database.db_connection import execute_query, fetch_all, fetch_one, get_db_connection
from services.resume_matcher import match_candidates_to_job


def safe_json_list(raw_value) -> list:
    """Parse a JSON-encoded list or comma-separated fallback into a Python list."""
    if not raw_value:
        return []
    if isinstance(raw_value, list):
        return raw_value
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                pass
        return [item.strip() for item in stripped.split(",") if item.strip()]
    return []


def hydrate_application_row(row: dict) -> dict:
    """Attach parsed list fields to an application+candidate query row."""
    if not row:
        return row
    item = dict(row)
    item["extracted_skills_list"] = safe_json_list(item.get("extracted_skills"))
    item["matched_skills_list"] = safe_json_list(item.get("matched_skills"))
    item["missing_skills_list"] = safe_json_list(item.get("missing_skills"))
    item["preferred_matched_list"] = safe_json_list(item.get("preferred_matched_skills"))
    item["unavailable_criteria_list"] = safe_json_list(item.get("unavailable_criteria"))
    item["previous_companies_list"] = safe_json_list(item.get("previous_companies"))
    item["certifications_list"] = safe_json_list(item.get("certifications"))
    item["projects_list"] = safe_json_list(item.get("projects"))

    # Convert Decimal scores to float for JSON/template rendering
    for num_col in ("similarity_score", "skill_score", "experience_score", "education_score", "final_score", "experience"):
        if item.get(num_col) is not None:
            item[num_col] = float(item[num_col])
    return item


def get_recruiter_weights(recruiter_id: int) -> dict[str, float]:
    """Fetch configurable scoring weights for a recruiter, falling back to Config defaults."""
    row = fetch_one(
        """
        SELECT similarity_weight, skill_weight, experience_weight, education_weight
        FROM recruiter_settings
        WHERE recruiter_id = %s
        """,
        (recruiter_id,),
    )
    if not row:
        return dict(Config.DEFAULT_WEIGHTS)
    return {
        "similarity": float(row["similarity_weight"]),
        "skills": float(row["skill_weight"]),
        "experience": float(row["experience_weight"]),
        "education": float(row["education_weight"]),
    }


def rescore_job_applications(job_id: int, recruiter_id: int) -> int:
    """
    Re-evaluate TF-IDF similarity and weighted scores for all candidates
    screened against a job. Returns number of updated applications.
    """
    job = fetch_one(
        "SELECT * FROM jobs WHERE job_id = %s AND recruiter_id = %s",
        (job_id, recruiter_id),
    )
    if not job:
        return 0

    rows = fetch_all(
        """
        SELECT a.application_id, c.candidate_id, c.candidate_name, c.resume_text,
               c.extracted_skills, c.education, c.experience
        FROM applications a
        JOIN candidates c ON a.candidate_id = c.candidate_id
        WHERE a.job_id = %s
        """,
        (job_id,),
    )
    if not rows:
        return 0

    candidates = []
    app_by_cand = {}
    for r in rows:
        app_by_cand[r["candidate_id"]] = r["application_id"]
        candidates.append({
            "candidate_id": r["candidate_id"],
            "candidate_name": r["candidate_name"],
            "resume_text": r["resume_text"],
            "extracted_skills": safe_json_list(r["extracted_skills"]),
            "education": r["education"],
            "experience": float(r["experience"]) if r["experience"] is not None else None,
        })

    weights = get_recruiter_weights(recruiter_id)
    ranked = match_candidates_to_job(job, candidates, weights=weights)

    with get_db_connection() as conn:
        with conn.cursor() as cursor:
            for item in ranked:
                app_id = app_by_cand[item["candidate_id"]]
                cursor.execute(
                    """
                    UPDATE applications
                    SET similarity_score = %s,
                        skill_score = %s,
                        experience_score = %s,
                        education_score = %s,
                        final_score = %s,
                        matched_skills = %s,
                        missing_skills = %s,
                        preferred_matched_skills = %s,
                        unavailable_criteria = %s
                    WHERE application_id = %s
                    """,
                    (
                        item["similarity_score"],
                        item["skill_score"],
                        item["experience_score"],
                        item["education_score"],
                        item["final_score"],
                        json.dumps(item["matched_skills"]),
                        json.dumps(item["missing_skills"]),
                        json.dumps(item["preferred_matched_skills"]),
                        json.dumps(item["unavailable_criteria"]),
                        app_id,
                    ),
                )
    return len(ranked)


def get_ranked_applications_for_job(job_id: int, recruiter_id: int) -> list[dict]:
    """Return all applications for a job owned by recruiter_id, ordered by final_score DESC."""
    rows = fetch_all(
        """
        SELECT a.*, c.candidate_name, c.email, c.phone, c.resume_filename,
               c.original_filename, c.extracted_skills, c.education, c.experience,
               c.previous_companies, c.certifications, c.projects,
               j.job_title, j.company_name
        FROM applications a
        JOIN candidates c ON a.candidate_id = c.candidate_id
        JOIN jobs j ON a.job_id = j.job_id
        WHERE a.job_id = %s AND j.recruiter_id = %s
        ORDER BY a.final_score DESC, a.screened_at DESC
        """,
        (job_id, recruiter_id),
    )
    hydrated = [hydrate_application_row(r) for r in rows]
    for idx, item in enumerate(hydrated, start=1):
        item["rank"] = idx
    return hydrated


def delete_application_and_cleanup(application_id: int, recruiter_id: int, upload_folder: str) -> bool:
    """
    Delete an application owned by recruiter_id. If the underlying candidate
    has no remaining applications, also remove the candidate row and stored file.
    """
    row = fetch_one(
        """
        SELECT a.application_id, a.candidate_id, c.resume_filename
        FROM applications a
        JOIN jobs j ON a.job_id = j.job_id
        JOIN candidates c ON a.candidate_id = c.candidate_id
        WHERE a.application_id = %s AND j.recruiter_id = %s
        """,
        (application_id, recruiter_id),
    )
    if not row:
        return False

    candidate_id = row["candidate_id"]
    resume_filename = row["resume_filename"]

    execute_query("DELETE FROM applications WHERE application_id = %s", (application_id,))

    remaining = fetch_one(
        "SELECT COUNT(*) AS cnt FROM applications WHERE candidate_id = %s",
        (candidate_id,),
    )
    if remaining and remaining["cnt"] == 0:
        execute_query("DELETE FROM candidates WHERE candidate_id = %s", (candidate_id,))
        if resume_filename:
            filepath = os.path.join(upload_folder, resume_filename)
            if os.path.isfile(filepath):
                try:
                    os.remove(filepath)
                except OSError:
                    pass
    return True
