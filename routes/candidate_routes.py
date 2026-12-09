"""Resume upload, ML screening results, candidate profile, status, and comparison routes."""
import json
import os
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for

from config import Config
from database.db_connection import execute_query, fetch_all, fetch_one
from routes.auth_routes import login_required
from services.resume_parser import extract_resume_details, extract_resume_text, save_validated_resume
from services.screening_service import (
    delete_application_and_cleanup,
    get_ranked_applications_for_job,
    hydrate_application_row,
    rescore_job_applications,
)
from services.skill_extractor import parse_skill_list

candidates_bp = Blueprint("candidates", __name__)


@candidates_bp.route("/upload", methods=["GET"])
@candidates_bp.route("/jobs/<int:job_id>/upload", methods=["GET"])
@login_required
def upload_page(job_id: int = None):
    """Render the multi-resume drag-and-drop upload page."""
    recruiter_id = session["recruiter_id"]
    jobs = fetch_all(
        "SELECT job_id, job_title, company_name FROM jobs WHERE recruiter_id = %s ORDER BY created_at DESC",
        (recruiter_id,),
    )
    selected_job_id = job_id or request.args.get("job_id", type=int)
    if not selected_job_id and jobs:
        selected_job_id = jobs[0]["job_id"]

    return render_template(
        "upload_resume.html",
        jobs=jobs,
        selected_job_id=selected_job_id,
        max_mb=current_app.config.get("MAX_FILE_SIZE_MB", 5),
    )


@candidates_bp.route("/api/upload-resumes", methods=["POST"])
@candidates_bp.route("/upload", methods=["POST"])
@login_required
def process_resume_uploads():
    """
    Handle simultaneous multi-resume upload, validation, duplicate detection,
    text/information extraction, DB storage, and dynamic ML scoring.
    """
    recruiter_id = session["recruiter_id"]
    wants_json = request.path.startswith("/api/") or request.headers.get("X-Requested-With") == "XMLHttpRequest"

    job_id = request.form.get("job_id", type=int)
    if not job_id:
        msg = "Please select a job opening before uploading resumes."
        if wants_json:
            return jsonify({"ok": False, "error": msg}), 400
        flash(msg, "danger")
        return redirect(url_for("candidates.upload_page"))

    job = fetch_one(
        "SELECT * FROM jobs WHERE job_id = %s AND recruiter_id = %s",
        (job_id, recruiter_id),
    )
    if not job:
        msg = "Selected job opening was not found."
        if wants_json:
            return jsonify({"ok": False, "error": msg}), 404
        flash(msg, "danger")
        return redirect(url_for("candidates.upload_page"))

    files = request.files.getlist("resumes")
    files = [f for f in files if f and f.filename]
    if not files:
        msg = "Please choose at least one PDF or DOCX resume file."
        if wants_json:
            return jsonify({"ok": False, "error": msg}), 400
        flash(msg, "warning")
        return redirect(url_for("candidates.upload_page", job_id=job_id))

    upload_folder = current_app.config["UPLOAD_FOLDER"]
    max_bytes = current_app.config["MAX_SINGLE_FILE_BYTES"]

    results_summary = []
    any_added = False

    for file_storage in files:
        saved = save_validated_resume(file_storage, upload_folder, max_bytes)
        if not saved["ok"]:
            results_summary.append({
                "filename": saved["original_filename"],
                "status": "error",
                "message": saved["error"],
            })
            continue

        file_hash = saved["file_hash"]
        filepath = saved["filepath"]

        # Check duplicate upload for this job via file_hash
        dup_for_job = fetch_one(
            """
            SELECT a.application_id
            FROM applications a
            JOIN candidates c ON a.candidate_id = c.candidate_id
            WHERE a.job_id = %s AND c.file_hash = %s
            """,
            (job_id, file_hash),
        )
        if dup_for_job:
            try:
                os.remove(filepath)
            except OSError:
                pass
            results_summary.append({
                "filename": saved["original_filename"],
                "status": "duplicate",
                "message": "Duplicate resume skipped (already screened for this job).",
            })
            continue

        # Extract text
        try:
            raw_text = extract_resume_text(file_bytes=saved["bytes"], ext=saved["ext"])
        except Exception as exc:
            try:
                os.remove(filepath)
            except OSError:
                pass
            results_summary.append({
                "filename": saved["original_filename"],
                "status": "error",
                "message": f"Failed to extract text: {exc}",
            })
            continue

        if not raw_text or len(raw_text.strip()) < 15:
            try:
                os.remove(filepath)
            except OSError:
                pass
            results_summary.append({
                "filename": saved["original_filename"],
                "status": "error",
                "message": "Resume contains no readable text (empty or image-only scan).",
            })
            continue

        # Reuse existing candidate row if same exact resume file was uploaded for another job
        existing_cand = fetch_one(
            "SELECT candidate_id, candidate_name FROM candidates WHERE file_hash = %s",
            (file_hash,),
        )
        if existing_cand:
            try:
                os.remove(filepath)
            except OSError:
                pass
            candidate_id = existing_cand["candidate_id"]
            cand_display = existing_cand["candidate_name"] or saved["original_filename"]
        else:
            details = extract_resume_details(raw_text)
            cand_insert = execute_query(
                """
                INSERT INTO candidates (
                    candidate_name, email, phone, resume_filename, original_filename,
                    file_hash, resume_text, extracted_skills, education, experience,
                    previous_companies, certifications, projects
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    details["candidate_name"],
                    details["email"],
                    details["phone"],
                    saved["stored_filename"],
                    saved["original_filename"],
                    file_hash,
                    details["resume_text"],
                    json.dumps(details["technical_skills"]),
                    details["education"],
                    details["experience_years"],
                    json.dumps(details["previous_companies"]),
                    json.dumps(details["certifications"]),
                    json.dumps(details["projects"]),
                ),
            )
            candidate_id = cand_insert["lastrowid"]
            cand_display = details["candidate_name"] or saved["original_filename"]

        # Create initial application record + initial status history
        app_insert = execute_query(
            """
            INSERT INTO applications (candidate_id, job_id, application_status)
            VALUES (%s, %s, 'New')
            """,
            (candidate_id, job_id),
        )
        execute_query(
            """
            INSERT INTO application_status_history (application_id, old_status, new_status)
            VALUES (%s, NULL, 'New')
            """,
            (app_insert["lastrowid"],),
        )
        any_added = True
        results_summary.append({
            "filename": saved["original_filename"],
            "candidate": cand_display,
            "status": "success",
            "message": "Uploaded, parsed, and queued for ranking.",
        })

    if any_added:
        rescore_job_applications(job_id, recruiter_id)

    success_count = sum(1 for r in results_summary if r["status"] == "success")
    dup_count = sum(1 for r in results_summary if r["status"] == "duplicate")
    err_count = sum(1 for r in results_summary if r["status"] == "error")

    if wants_json:
        return jsonify({
            "ok": True,
            "results": results_summary,
            "summary": {
                "success": success_count,
                "duplicate": dup_count,
                "error": err_count,
            },
            "redirect_url": url_for("candidates.screening_results", job_id=job_id),
        })

    if success_count:
        flash(f"Successfully processed and ranked {success_count} resume(s).", "success")
    if dup_count:
        flash(f"Skipped {dup_count} duplicate resume(s).", "warning")
    if err_count:
        flash(f"{err_count} file(s) could not be processed.", "danger")
    return redirect(url_for("candidates.screening_results", job_id=job_id))


@candidates_bp.route("/results")
@candidates_bp.route("/jobs/<int:job_id>/results")
@login_required
def screening_results(job_id: int = None):
    """Display ranked candidate screening results with multi-criteria filtering."""
    recruiter_id = session["recruiter_id"]
    jobs = fetch_all(
        "SELECT job_id, job_title, company_name FROM jobs WHERE recruiter_id = %s ORDER BY created_at DESC",
        (recruiter_id,),
    )

    selected_job_id = job_id or request.args.get("job_id", type=int)
    if not selected_job_id and jobs:
        selected_job_id = jobs[0]["job_id"]

    selected_job = None
    applications = []
    if selected_job_id:
        selected_job = fetch_one(
            "SELECT * FROM jobs WHERE job_id = %s AND recruiter_id = %s",
            (selected_job_id, recruiter_id),
        )
        if selected_job:
            selected_job["required_skills_list"] = parse_skill_list(selected_job.get("required_skills", ""))
            applications = get_ranked_applications_for_job(selected_job_id, recruiter_id)

    # Filter parameters
    min_score = request.args.get("min_score", type=float)
    skill_filter = (request.args.get("skill") or "").strip().lower()
    min_exp = request.args.get("min_exp", type=float)
    edu_filter = (request.args.get("education") or "").strip().lower()
    status_filter = (request.args.get("status") or "").strip()
    search_q = (request.args.get("q") or "").strip().lower()

    filtered = []
    for app in applications:
        if min_score is not None and app["final_score"] < min_score:
            continue
        if skill_filter:
            all_skills_lower = [s.lower() for s in app["extracted_skills_list"]]
            if not any(skill_filter in s for s in all_skills_lower):
                continue
        if min_exp is not None:
            if app["experience"] is None or app["experience"] < min_exp:
                continue
        if edu_filter:
            edu_text = (app.get("education") or "").lower()
            if edu_filter not in edu_text:
                continue
        if status_filter and app["application_status"] != status_filter:
            continue
        if search_q:
            haystack = " ".join([
                app.get("candidate_name") or "",
                app.get("email") or "",
                " ".join(app["extracted_skills_list"]),
            ]).lower()
            if search_q not in haystack:
                continue
        filtered.append(app)

    return render_template(
        "results.html",
        jobs=jobs,
        selected_job=selected_job,
        applications=filtered,
        total_count=len(applications),
        statuses=Config.APPLICATION_STATUSES,
        filters={
            "min_score": min_score if min_score is not None else "",
            "skill": request.args.get("skill", ""),
            "min_exp": min_exp if min_exp is not None else "",
            "education": request.args.get("education", ""),
            "status": status_filter,
            "q": request.args.get("q", ""),
        },
    )


@candidates_bp.route("/candidates/<int:application_id>")
@login_required
def candidate_profile(application_id: int):
    """Display detailed extracted candidate profile, ML score breakdown, and status history."""
    recruiter_id = session["recruiter_id"]
    row = fetch_one(
        """
        SELECT a.*, c.candidate_name, c.email, c.phone, c.resume_filename,
               c.original_filename, c.resume_text, c.extracted_skills, c.education,
               c.experience, c.previous_companies, c.certifications, c.projects,
               c.created_at AS candidate_created_at,
               j.job_title, j.company_name, j.required_skills, j.preferred_skills,
               j.min_experience, j.required_education
        FROM applications a
        JOIN candidates c ON a.candidate_id = c.candidate_id
        JOIN jobs j ON a.job_id = j.job_id
        WHERE a.application_id = %s AND j.recruiter_id = %s
        """,
        (application_id, recruiter_id),
    )
    if not row:
        flash("Candidate application record not found.", "danger")
        return redirect(url_for("candidates.screening_results"))

    app_data = hydrate_application_row(row)
    history = fetch_all(
        """
        SELECT old_status, new_status, changed_at
        FROM application_status_history
        WHERE application_id = %s
        ORDER BY changed_at DESC, history_id DESC
        """,
        (application_id,),
    )

    return render_template(
        "candidate_profile.html",
        app_data=app_data,
        history=history,
        statuses=Config.APPLICATION_STATUSES,
    )


@candidates_bp.route("/candidates/<int:application_id>/status", methods=["POST"])
@login_required
def update_status(application_id: int):
    """Update candidate application status and log history."""
    recruiter_id = session["recruiter_id"]
    wants_json = request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest"

    new_status = (
        request.json.get("status") if request.is_json else request.form.get("status")
    )
    if new_status not in Config.APPLICATION_STATUSES:
        msg = "Invalid application status selected."
        if wants_json:
            return jsonify({"ok": False, "error": msg}), 400
        flash(msg, "danger")
        return redirect(url_for("candidates.candidate_profile", application_id=application_id))

    current = fetch_one(
        """
        SELECT a.application_id, a.application_status
        FROM applications a
        JOIN jobs j ON a.job_id = j.job_id
        WHERE a.application_id = %s AND j.recruiter_id = %s
        """,
        (application_id, recruiter_id),
    )
    if not current:
        msg = "Candidate application record not found."
        if wants_json:
            return jsonify({"ok": False, "error": msg}), 404
        flash(msg, "danger")
        return redirect(url_for("candidates.screening_results"))

    old_status = current["application_status"]
    if old_status != new_status:
        execute_query(
            "UPDATE applications SET application_status = %s WHERE application_id = %s",
            (new_status, application_id),
        )
        execute_query(
            """
            INSERT INTO application_status_history (application_id, old_status, new_status)
            VALUES (%s, %s, %s)
            """,
            (application_id, old_status, new_status),
        )

    if wants_json:
        return jsonify({"ok": True, "old_status": old_status, "new_status": new_status})

    flash(f"Application status updated to '{new_status}'.", "success")
    return redirect(
        request.form.get("next") or url_for("candidates.candidate_profile", application_id=application_id)
    )


@candidates_bp.route("/candidates/<int:application_id>/delete", methods=["POST"])
@login_required
def delete_candidate(application_id: int):
    """Delete a candidate application record and clean up orphaned files."""
    recruiter_id = session["recruiter_id"]
    job_row = fetch_one(
        """
        SELECT a.job_id
        FROM applications a
        JOIN jobs j ON a.job_id = j.job_id
        WHERE a.application_id = %s AND j.recruiter_id = %s
        """,
        (application_id, recruiter_id),
    )
    deleted = delete_application_and_cleanup(
        application_id,
        recruiter_id,
        current_app.config["UPLOAD_FOLDER"],
    )
    if not deleted:
        flash("Candidate record not found or permission denied.", "danger")
        return redirect(url_for("candidates.screening_results"))

    flash("Candidate record deleted.", "info")
    if job_row:
        return redirect(url_for("candidates.screening_results", job_id=job_row["job_id"]))
    return redirect(url_for("candidates.screening_results"))


@candidates_bp.route("/compare")
@login_required
def compare_candidates():
    """Side-by-side comparison of 2 or more candidates for a job."""
    recruiter_id = session["recruiter_id"]
    jobs = fetch_all(
        "SELECT job_id, job_title, company_name FROM jobs WHERE recruiter_id = %s ORDER BY created_at DESC",
        (recruiter_id,),
    )

    selected_job_id = request.args.get("job_id", type=int)
    if not selected_job_id and jobs:
        selected_job_id = jobs[0]["job_id"]

    selected_job = None
    all_candidates = []
    compared = []

    if selected_job_id:
        selected_job = fetch_one(
            "SELECT * FROM jobs WHERE job_id = %s AND recruiter_id = %s",
            (selected_job_id, recruiter_id),
        )
        if selected_job:
            all_candidates = get_ranked_applications_for_job(selected_job_id, recruiter_id)

    raw_ids = request.args.getlist("ids")
    selected_ids = []
    for item in raw_ids:
        for part in str(item).split(","):
            if part.strip().isdigit():
                selected_ids.append(int(part.strip()))

    if selected_ids:
        id_set = set(selected_ids)
        compared = [c for c in all_candidates if c["application_id"] in id_set]
    elif len(all_candidates) >= 2:
        compared = all_candidates[:2]
        selected_ids = [c["application_id"] for c in compared]

    return render_template(
        "comparison.html",
        jobs=jobs,
        selected_job=selected_job,
        all_candidates=all_candidates,
        compared=compared,
        selected_ids=selected_ids,
    )
