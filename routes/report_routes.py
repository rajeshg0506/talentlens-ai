"""Screening report preview and CSV/PDF download routes."""
import re
from flask import Blueprint, Response, flash, redirect, render_template, request, session, url_for

from database.db_connection import fetch_all, fetch_one
from routes.auth_routes import login_required
from services.report_generator import generate_csv_report, generate_pdf_report
from services.screening_service import get_ranked_applications_for_job

reports_bp = Blueprint("reports", __name__)


def _safe_report_slug(title: str) -> str:
    """Create a filesystem-safe slug for exported filenames."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (title or "job").strip()).strip("_").lower()
    return slug[:50] or "screening_report"


@reports_bp.route("/reports")
@login_required
def reports_page():
    """Render screening reports overview and preview for the selected job."""
    recruiter_id = session["recruiter_id"]
    jobs = fetch_all(
        """
        SELECT j.*,
               COUNT(a.application_id) AS total_screened,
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

    selected_job_id = request.args.get("job_id", type=int)
    if not selected_job_id and jobs:
        selected_job_id = jobs[0]["job_id"]

    selected_job = None
    ranked = []
    if selected_job_id:
        selected_job = fetch_one(
            "SELECT * FROM jobs WHERE job_id = %s AND recruiter_id = %s",
            (selected_job_id, recruiter_id),
        )
        if selected_job:
            ranked = get_ranked_applications_for_job(selected_job_id, recruiter_id)

    return render_template(
        "reports.html",
        jobs=jobs,
        selected_job=selected_job,
        ranked_candidates=ranked,
    )


@reports_bp.route("/reports/<int:job_id>/csv")
@login_required
def download_csv(job_id: int):
    """Download job screening report as CSV."""
    recruiter_id = session["recruiter_id"]
    job = fetch_one(
        "SELECT * FROM jobs WHERE job_id = %s AND recruiter_id = %s",
        (job_id, recruiter_id),
    )
    if not job:
        flash("Job opening not found.", "danger")
        return redirect(url_for("reports.reports_page"))

    ranked = get_ranked_applications_for_job(job_id, recruiter_id)
    csv_bytes = generate_csv_report(job, ranked)
    filename = f"screening_report_{_safe_report_slug(job['job_title'])}.csv"

    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@reports_bp.route("/reports/<int:job_id>/pdf")
@login_required
def download_pdf(job_id: int):
    """Download job screening report as PDF."""
    recruiter_id = session["recruiter_id"]
    job = fetch_one(
        "SELECT * FROM jobs WHERE job_id = %s AND recruiter_id = %s",
        (job_id, recruiter_id),
    )
    if not job:
        flash("Job opening not found.", "danger")
        return redirect(url_for("reports.reports_page"))

    ranked = get_ranked_applications_for_job(job_id, recruiter_id)
    pdf_bytes = generate_pdf_report(job, ranked)
    filename = f"screening_report_{_safe_report_slug(job['job_title'])}.pdf"

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
