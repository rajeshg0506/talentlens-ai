"""Recruiter dashboard and job management routes."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from config import Config
from database.db_connection import execute_query, fetch_all, fetch_one
from routes.auth_routes import login_required
from services.screening_service import get_ranked_applications_for_job, hydrate_application_row, rescore_job_applications
from services.skill_extractor import parse_skill_list

jobs_bp = Blueprint("jobs", __name__)


def _parse_optional_float(raw_val: str) -> float | None:
    """Parse optional numeric input, returning None if blank."""
    cleaned = (raw_val or "").strip()
    if not cleaned:
        return None
    return float(cleaned)


@jobs_bp.route("/")
@jobs_bp.route("/dashboard")
@login_required
def dashboard():
    """Render the recruiter analytics dashboard."""
    recruiter_id = session["recruiter_id"]

    stats_row = fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM jobs WHERE recruiter_id = %s) AS total_jobs,
            (SELECT COUNT(DISTINCT a.candidate_id)
             FROM applications a
             JOIN jobs j ON a.job_id = j.job_id
             WHERE j.recruiter_id = %s) AS total_resumes,
            (SELECT COUNT(*)
             FROM applications a
             JOIN jobs j ON a.job_id = j.job_id
             WHERE j.recruiter_id = %s) AS total_screened,
            (SELECT COALESCE(ROUND(AVG(a.final_score), 1), 0.0)
             FROM applications a
             JOIN jobs j ON a.job_id = j.job_id
             WHERE j.recruiter_id = %s) AS avg_score
        """,
        (recruiter_id, recruiter_id, recruiter_id, recruiter_id),
    ) or {"total_jobs": 0, "total_resumes": 0, "total_screened": 0, "avg_score": 0.0}

    status_rows = fetch_all(
        """
        SELECT a.application_status, COUNT(*) AS cnt
        FROM applications a
        JOIN jobs j ON a.job_id = j.job_id
        WHERE j.recruiter_id = %s
        GROUP BY a.application_status
        """,
        (recruiter_id,),
    )
    status_counts = {s: 0 for s in Config.APPLICATION_STATUSES}
    for r in status_rows:
        status_counts[r["application_status"]] = r["cnt"]

    score_rows = fetch_all(
        """
        SELECT a.final_score
        FROM applications a
        JOIN jobs j ON a.job_id = j.job_id
        WHERE j.recruiter_id = %s
        """,
        (recruiter_id,),
    )
    score_buckets = {"0-39%": 0, "40-59%": 0, "60-79%": 0, "80-100%": 0}
    for r in score_rows:
        sc = float(r["final_score"])
        if sc < 40:
            score_buckets["0-39%"] += 1
        elif sc < 60:
            score_buckets["40-59%"] += 1
        elif sc < 80:
            score_buckets["60-79%"] += 1
        else:
            score_buckets["80-100%"] += 1

    top_candidates_raw = fetch_all(
        """
        SELECT a.*, c.candidate_name, c.email, c.extracted_skills, c.experience,
               j.job_title, j.company_name
        FROM applications a
        JOIN candidates c ON a.candidate_id = c.candidate_id
        JOIN jobs j ON a.job_id = j.job_id
        WHERE j.recruiter_id = %s
        ORDER BY a.final_score DESC, a.screened_at DESC
        LIMIT 6
        """,
        (recruiter_id,),
    )
    top_candidates = [hydrate_application_row(r) for r in top_candidates_raw]

    recent_activity_raw = fetch_all(
        """
        SELECT a.application_id, a.final_score, a.application_status, a.screened_at,
               c.candidate_name, c.email, j.job_id, j.job_title
        FROM applications a
        JOIN candidates c ON a.candidate_id = c.candidate_id
        JOIN jobs j ON a.job_id = j.job_id
        WHERE j.recruiter_id = %s
        ORDER BY a.screened_at DESC
        LIMIT 8
        """,
        (recruiter_id,),
    )

    return render_template(
        "dashboard.html",
        stats=stats_row,
        status_counts=status_counts,
        score_buckets=score_buckets,
        top_candidates=top_candidates,
        recent_activity=recent_activity_raw,
    )


@jobs_bp.route("/jobs")
@login_required
def list_jobs():
    """List all job openings created by the logged-in recruiter."""
    recruiter_id = session["recruiter_id"]
    search = (request.args.get("q") or "").strip()

    if search:
        like_term = f"%{search}%"
        jobs = fetch_all(
            """
            SELECT j.*,
                   COUNT(a.application_id) AS candidate_count,
                   COALESCE(ROUND(AVG(a.final_score), 1), 0.0) AS avg_score,
                   COALESCE(MAX(a.final_score), 0.0) AS top_score
            FROM jobs j
            LEFT JOIN applications a ON j.job_id = a.job_id
            WHERE j.recruiter_id = %s
              AND (j.job_title LIKE %s OR j.company_name LIKE %s OR j.required_skills LIKE %s OR j.location LIKE %s)
            GROUP BY j.job_id
            ORDER BY j.created_at DESC
            """,
            (recruiter_id, like_term, like_term, like_term, like_term),
        )
    else:
        jobs = fetch_all(
            """
            SELECT j.*,
                   COUNT(a.application_id) AS candidate_count,
                   COALESCE(ROUND(AVG(a.final_score), 1), 0.0) AS avg_score,
                   COALESCE(MAX(a.final_score), 0.0) AS top_score
            FROM jobs j
            LEFT JOIN applications a ON j.job_id = a.job_id
            WHERE j.recruiter_id = %s
            GROUP BY j.job_id
            ORDER BY j.created_at DESC
            """,
            (recruiter_id,),
        )

    for j in jobs:
        j["required_skills_list"] = parse_skill_list(j.get("required_skills", ""))
        j["preferred_skills_list"] = parse_skill_list(j.get("preferred_skills", ""))

    return render_template("jobs.html", jobs=jobs, search=search)


@jobs_bp.route("/jobs/create", methods=["GET", "POST"])
@login_required
def create_job():
    """Create a new job opening."""
    recruiter_id = session["recruiter_id"]

    if request.method == "POST":
        form_data = _extract_job_form(request.form)
        errors = _validate_job_form(form_data)

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("create_job.html", job=form_data, is_edit=False)

        res = execute_query(
            """
            INSERT INTO jobs (
                recruiter_id, job_title, company_name, job_description,
                required_skills, preferred_skills, min_experience, max_experience,
                required_education, location, employment_type
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                recruiter_id,
                form_data["job_title"],
                form_data["company_name"],
                form_data["job_description"],
                form_data["required_skills"],
                form_data["preferred_skills"],
                form_data["min_experience"],
                form_data["max_experience"],
                form_data["required_education"],
                form_data["location"],
                form_data["employment_type"],
            ),
        )
        flash("Job opening created successfully!", "success")
        return redirect(url_for("jobs.job_detail", job_id=res["lastrowid"]))

    return render_template("create_job.html", job={}, is_edit=False)


@jobs_bp.route("/jobs/<int:job_id>")
@login_required
def job_detail(job_id: int):
    """Display full job details and screened candidates for that job."""
    recruiter_id = session["recruiter_id"]
    job = fetch_one(
        "SELECT * FROM jobs WHERE job_id = %s AND recruiter_id = %s",
        (job_id, recruiter_id),
    )
    if not job:
        flash("Job opening not found.", "danger")
        return redirect(url_for("jobs.list_jobs"))

    job["required_skills_list"] = parse_skill_list(job.get("required_skills", ""))
    job["preferred_skills_list"] = parse_skill_list(job.get("preferred_skills", ""))
    applications = get_ranked_applications_for_job(job_id, recruiter_id)

    avg_score = round(sum(a["final_score"] for a in applications) / len(applications), 1) if applications else 0.0
    shortlisted_count = sum(1 for a in applications if a["application_status"] in {"Shortlisted", "Interview Scheduled", "Selected"})

    return render_template(
        "job_detail.html",
        job=job,
        applications=applications,
        avg_score=avg_score,
        shortlisted_count=shortlisted_count,
    )


@jobs_bp.route("/jobs/<int:job_id>/edit", methods=["GET", "POST"])
@login_required
def edit_job(job_id: int):
    """Edit an existing job opening and optionally re-score its candidates."""
    recruiter_id = session["recruiter_id"]
    existing = fetch_one(
        "SELECT * FROM jobs WHERE job_id = %s AND recruiter_id = %s",
        (job_id, recruiter_id),
    )
    if not existing:
        flash("Job opening not found.", "danger")
        return redirect(url_for("jobs.list_jobs"))

    if request.method == "POST":
        form_data = _extract_job_form(request.form)
        form_data["job_id"] = job_id
        errors = _validate_job_form(form_data)
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("create_job.html", job=form_data, is_edit=True)

        execute_query(
            """
            UPDATE jobs
            SET job_title = %s,
                company_name = %s,
                job_description = %s,
                required_skills = %s,
                preferred_skills = %s,
                min_experience = %s,
                max_experience = %s,
                required_education = %s,
                location = %s,
                employment_type = %s
            WHERE job_id = %s AND recruiter_id = %s
            """,
            (
                form_data["job_title"],
                form_data["company_name"],
                form_data["job_description"],
                form_data["required_skills"],
                form_data["preferred_skills"],
                form_data["min_experience"],
                form_data["max_experience"],
                form_data["required_education"],
                form_data["location"],
                form_data["employment_type"],
                job_id,
                recruiter_id,
            ),
        )
        updated_apps = rescore_job_applications(job_id, recruiter_id)
        if updated_apps:
            flash(f"Job updated and {updated_apps} candidate(s) automatically re-scored.", "success")
        else:
            flash("Job opening updated successfully.", "success")
        return redirect(url_for("jobs.job_detail", job_id=job_id))

    return render_template("create_job.html", job=existing, is_edit=True)


@jobs_bp.route("/jobs/<int:job_id>/delete", methods=["POST"])
@login_required
def delete_job(job_id: int):
    """Delete a job opening owned by the current recruiter."""
    recruiter_id = session["recruiter_id"]
    res = execute_query(
        "DELETE FROM jobs WHERE job_id = %s AND recruiter_id = %s",
        (job_id, recruiter_id),
    )
    if res["rowcount"] == 0:
        flash("Job opening not found or permission denied.", "danger")
    else:
        flash("Job opening and associated screening records deleted.", "info")
    return redirect(url_for("jobs.list_jobs"))


def _extract_job_form(form) -> dict:
    """Extract and strip job form fields."""
    min_exp = None
    max_exp = None
    exp_parse_error = False
    try:
        min_exp = _parse_optional_float(form.get("min_experience", ""))
        max_exp = _parse_optional_float(form.get("max_experience", ""))
    except ValueError:
        exp_parse_error = True

    req_skills = ", ".join(parse_skill_list(form.get("required_skills", "")))
    pref_skills = ", ".join(parse_skill_list(form.get("preferred_skills", "")))

    return {
        "job_title": (form.get("job_title") or "").strip(),
        "company_name": (form.get("company_name") or "").strip(),
        "job_description": (form.get("job_description") or "").strip(),
        "required_skills": req_skills,
        "preferred_skills": pref_skills,
        "min_experience": min_exp,
        "max_experience": max_exp,
        "required_education": (form.get("required_education") or "").strip() or None,
        "location": (form.get("location") or "").strip() or None,
        "employment_type": (form.get("employment_type") or "Full-time").strip(),
        "_exp_parse_error": exp_parse_error,
    }


def _validate_job_form(data: dict) -> list[str]:
    """Validate job creation/edit fields."""
    errors = []
    if len(data["job_title"]) < 2:
        errors.append("Job title is required.")
    if len(data["company_name"]) < 2:
        errors.append("Company name is required.")
    if len(data["job_description"]) < 20:
        errors.append("Job description must be at least 20 characters.")
    if not data["required_skills"]:
        errors.append("Please specify at least one required skill.")
    if data.get("_exp_parse_error"):
        errors.append("Experience values must be valid numbers.")
    else:
        if data["min_experience"] is not None and data["min_experience"] < 0:
            errors.append("Minimum experience cannot be negative.")
        if data["max_experience"] is not None and data["max_experience"] < 0:
            errors.append("Maximum experience cannot be negative.")
        if (
            data["min_experience"] is not None
            and data["max_experience"] is not None
            and data["max_experience"] < data["min_experience"]
        ):
            errors.append("Maximum experience must be greater than or equal to minimum experience.")
    return errors
