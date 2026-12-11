"""Flask routes for the AI-Powered ATS Resume Analyzer workflow."""
import json
import os
import re
import uuid
from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from database.db_connection import execute_query, fetch_all, fetch_one
from services.ats_score_calculator import calculate_ats_analysis
from services.job_description_analyzer import analyze_job_description, apply_user_keyword_edits
from services.report_generator import generate_ats_csv_report, generate_ats_pdf_report
from services.resume_parser import (
    extract_resume_details,
    extract_resume_text,
    inspect_document_structure,
    save_validated_resume,
)

ats_bp = Blueprint("ats", __name__, url_prefix="/ats")


def _cache_dir() -> str:
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], "ats_cache")
    os.makedirs(path, exist_ok=True)
    return path


def _save_ats_state(key: str, payload: dict) -> None:
    """Persist intermediate JD or full ATS analysis payload on disk keyed by UUID."""
    filepath = os.path.join(_cache_dir(), f"{key}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def _load_ats_state(key: str | None) -> dict | None:
    """Load cached ATS JD or analysis payload by UUID."""
    if not key or not re.match(r"^[a-f0-9]{32}$", str(key)):
        return None
    filepath = os.path.join(_cache_dir(), f"{key}.json")
    if not os.path.isfile(filepath):
        return None
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _persist_analysis_to_db(analysis: dict) -> int | None:
    """Best-effort persistence of ATS analysis into MySQL ats_analyses table."""
    jd = analysis.get("analyzed_jd") or {}
    resume = analysis.get("resume_details") or {}
    try:
        res = execute_query(
            """
            INSERT INTO ats_analyses (
                recruiter_id, job_title, company_name, job_description,
                extracted_jd_json, candidate_name, candidate_email, resume_filename,
                ats_score, component_scores_json, keyword_match_json,
                format_report_json, suggestions_json
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                session.get("recruiter_id"),
                jd.get("job_title", "Target Role")[:180],
                (jd.get("company_name") or "")[:180] or None,
                jd.get("job_description", ""),
                json.dumps(jd),
                (resume.get("candidate_name") or "")[:180] or None,
                (resume.get("email") or "")[:191] or None,
                resume.get("original_filename"),
                float(analysis.get("ats_score", 0.0)),
                json.dumps(analysis.get("score_breakdown", [])),
                json.dumps(analysis.get("keyword_match", {})),
                json.dumps(analysis.get("format_report", {})),
                json.dumps(analysis.get("suggestions", {})),
            ),
        )
        return res["lastrowid"]
    except Exception:
        return None


def _get_active_jd() -> dict | None:
    return _load_ats_state(session.get("ats_jd_key"))


def _get_active_analysis() -> dict | None:
    return _load_ats_state(session.get("ats_analysis_key"))


@ats_bp.route("", strict_slashes=False)
@ats_bp.route("/", strict_slashes=False)
@ats_bp.route("/home")
def home():
    """ATS Resume Analyzer landing page (Page 1: Home)."""
    recent_analyses = []
    try:
        recent_analyses = fetch_all(
            """
            SELECT analysis_id, job_title, company_name, candidate_name, ats_score, created_at
            FROM ats_analyses
            ORDER BY created_at DESC
            LIMIT 5
            """
        )
    except Exception:
        recent_analyses = []

    return render_template(
        "ats/home.html",
        active_jd=_get_active_jd(),
        active_analysis=_get_active_analysis(),
        recent_analyses=recent_analyses,
        step=1,
    )


@ats_bp.route("/job-input", methods=["GET", "POST"])
def job_input():
    """Job Description Input page (Page 2: Job Description Input)."""
    sample_jd_text = ""
    sample_path = os.path.join(current_app.config.get("SAMPLE_DATA_FOLDER", ""), "sample_job_description.txt")
    if os.path.isfile(sample_path):
        try:
            with open(sample_path, "r", encoding="utf-8") as f:
                sample_jd_text = f.read()
        except OSError:
            pass

    if request.method == "POST":
        job_title = (request.form.get("job_title") or "").strip()
        company_name = (request.form.get("company_name") or "").strip()
        job_description = (request.form.get("job_description") or "").strip()

        errors = []
        if len(job_title) < 2:
            errors.append("Please enter a Job Title (at least 2 characters).")
        if len(job_description) < 30:
            errors.append("Please paste a complete Job Description (at least 30 characters).")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "ats/job_input.html",
                form_data={"job_title": job_title, "company_name": company_name, "job_description": job_description},
                sample_jd_text=sample_jd_text,
                step=2,
            )

        analyzed = analyze_job_description(job_description, job_title=job_title, company_name=company_name)
        jd_key = uuid.uuid4().hex
        _save_ats_state(jd_key, analyzed)
        session["ats_jd_key"] = jd_key
        flash("Job description analyzed! Review or edit the extracted keywords below.", "success")
        return redirect(url_for("ats.extracted_keywords"))

    existing_jd = _get_active_jd() or {}
    return render_template(
        "ats/job_input.html",
        form_data=existing_jd,
        sample_jd_text=sample_jd_text,
        step=2,
    )


@ats_bp.route("/keywords", methods=["GET", "POST"])
def extracted_keywords():
    """Extracted Keywords review & edit page (Page 3: Extracted Keywords)."""
    analyzed_jd = _get_active_jd()
    if not analyzed_jd:
        flash("Please enter and analyze a job description first.", "warning")
        return redirect(url_for("ats.job_input"))

    if request.method == "POST":
        updated_jd = apply_user_keyword_edits(analyzed_jd, request.form)
        jd_key = session.get("ats_jd_key") or uuid.uuid4().hex
        _save_ats_state(jd_key, updated_jd)
        session["ats_jd_key"] = jd_key
        flash("Extracted keywords confirmed! Now upload your resume (PDF or DOCX).", "success")
        return redirect(url_for("ats.upload_resume"))

    return render_template("ats/keywords.html", jd=analyzed_jd, step=3)


@ats_bp.route("/upload", methods=["GET", "POST"])
def upload_resume():
    """Applicant Resume Upload page (Page 4: Resume Upload)."""
    analyzed_jd = _get_active_jd()
    if not analyzed_jd:
        flash("Please enter a job description and confirm keywords first.", "warning")
        return redirect(url_for("ats.job_input"))

    if request.method == "POST":
        file_storage = request.files.get("resume")
        if not file_storage or not file_storage.filename:
            flash("Please choose a PDF or DOCX resume file to analyze.", "warning")
            return render_template(
                "ats/upload.html",
                jd=analyzed_jd,
                max_mb=current_app.config.get("MAX_FILE_SIZE_MB", 5),
                step=4,
            )

        saved = save_validated_resume(
            file_storage,
            current_app.config["UPLOAD_FOLDER"],
            current_app.config["MAX_SINGLE_FILE_BYTES"],
        )
        if not saved["ok"]:
            flash(saved["error"], "danger")
            return render_template(
                "ats/upload.html",
                jd=analyzed_jd,
                max_mb=current_app.config.get("MAX_FILE_SIZE_MB", 5),
                step=4,
            )

        try:
            raw_text = extract_resume_text(file_bytes=saved["bytes"], ext=saved["ext"])
        except Exception as exc:
            raw_text = ""
            flash(f"Could not extract text from resume: {exc}", "danger")

        if not raw_text or len(raw_text.strip()) < 15:
            try:
                os.remove(saved["filepath"])
            except OSError:
                pass
            flash(
                "The uploaded resume contains no readable text (it may be empty or an image-only scan). "
                "Please upload a text-selectable PDF or DOCX resume.",
                "danger",
            )
            return render_template(
                "ats/upload.html",
                jd=analyzed_jd,
                max_mb=current_app.config.get("MAX_FILE_SIZE_MB", 5),
                step=4,
            )

        format_meta = inspect_document_structure(saved["bytes"], saved["ext"])
        resume_details = extract_resume_details(raw_text, format_metadata=format_meta)
        resume_details["original_filename"] = saved["original_filename"]
        resume_details["stored_filename"] = saved["stored_filename"]

        ats_result = calculate_ats_analysis(analyzed_jd, resume_details)
        ats_result["analyzed_jd"] = analyzed_jd
        # Keep serialized copy without huge unrenderable fields
        ats_result["resume_details"] = {
            k: v for k, v in resume_details.items() if k != "sections"
        }
        ats_result["resume_details"]["sections_present"] = sorted(
            [k for k in (resume_details.get("sections") or {}).keys() if k != "_header"]
        )

        db_id = _persist_analysis_to_db(ats_result)
        ats_result["analysis_id"] = db_id

        analysis_key = uuid.uuid4().hex
        _save_ats_state(analysis_key, ats_result)
        session["ats_analysis_key"] = analysis_key

        flash("ATS Resume Analysis complete!", "success")
        return redirect(url_for("ats.results_dashboard"))

    return render_template(
        "ats/upload.html",
        jd=analyzed_jd,
        max_mb=current_app.config.get("MAX_FILE_SIZE_MB", 5),
        step=4,
    )


@ats_bp.route("/analysis")
def ats_analysis():
    """Detailed Keyword & Scoring Analysis page (Page 5: ATS Analysis)."""
    analysis = _get_active_analysis()
    if not analysis:
        flash("Upload a resume first to view the detailed ATS keyword analysis.", "warning")
        return redirect(url_for("ats.upload_resume" if _get_active_jd() else "ats.job_input"))
    return render_template("ats/analysis.html", analysis=analysis, step=5)


@ats_bp.route("/results")
def results_dashboard():
    """ATS Results Dashboard (Page 6: Results Dashboard)."""
    analysis = _get_active_analysis()
    if not analysis:
        flash("Complete a resume upload to view your ATS Results Dashboard.", "warning")
        return redirect(url_for("ats.upload_resume" if _get_active_jd() else "ats.job_input"))
    return render_template("ats/results.html", analysis=analysis, step=6)


@ats_bp.route("/suggestions")
def improvement_suggestions():
    """Section-wise Improvement Suggestions & Format Checker page (Page 7: Improvement Suggestions)."""
    analysis = _get_active_analysis()
    if not analysis:
        flash("Run an ATS analysis first to view improvement suggestions.", "warning")
        return redirect(url_for("ats.upload_resume" if _get_active_jd() else "ats.job_input"))
    return render_template("ats/suggestions.html", analysis=analysis, step=7)


@ats_bp.route("/report")
def download_report_page():
    """ATS Report Preview & Export page (Page 8: Download Report)."""
    analysis = _get_active_analysis()
    if not analysis:
        flash("Run an ATS analysis first to preview or download reports.", "warning")
        return redirect(url_for("ats.upload_resume" if _get_active_jd() else "ats.job_input"))
    return render_template("ats/report.html", analysis=analysis, step=8)


@ats_bp.route("/report/pdf")
def download_ats_pdf():
    """Download ATS compatibility report as PDF."""
    analysis = _get_active_analysis()
    if not analysis:
        flash("No active ATS analysis found to export.", "warning")
        return redirect(url_for("ats.job_input"))

    pdf_bytes = generate_ats_pdf_report(analysis)
    job_title = (analysis.get("analyzed_jd") or {}).get("job_title", "ats_report")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", job_title).strip("_").lower()[:40] or "ats_report"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="ats_report_{slug}.pdf"'},
    )


@ats_bp.route("/report/csv")
def download_ats_csv():
    """Download ATS keyword analysis as CSV."""
    analysis = _get_active_analysis()
    if not analysis:
        flash("No active ATS analysis found to export.", "warning")
        return redirect(url_for("ats.job_input"))

    csv_bytes = generate_ats_csv_report(analysis)
    job_title = (analysis.get("analyzed_jd") or {}).get("job_title", "ats_keywords")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", job_title).strip("_").lower()[:40] or "ats_keywords"
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="ats_keyword_analysis_{slug}.csv"'},
    )
