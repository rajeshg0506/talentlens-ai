"""Sanity tests for Flask app factory, route registration, and Jinja2 template compilation."""
import os
from app import create_app


def test_all_required_routes_registered():
    flask_app = create_app()
    endpoints = {rule.endpoint for rule in flask_app.url_map.iter_rules()}
    expected = {
        "auth.login",
        "auth.register",
        "auth.logout",
        "auth.settings",
        "jobs.dashboard",
        "jobs.list_jobs",
        "jobs.create_job",
        "jobs.job_detail",
        "jobs.edit_job",
        "jobs.delete_job",
        "candidates.upload_page",
        "candidates.process_resume_uploads",
        "candidates.screening_results",
        "candidates.candidate_profile",
        "candidates.update_status",
        "candidates.delete_candidate",
        "candidates.compare_candidates",
        "reports.reports_page",
        "reports.download_csv",
        "reports.download_pdf",
        "health",
    }
    assert expected.issubset(endpoints)


def test_all_templates_compile_cleanly():
    flask_app = create_app()
    template_dir = os.path.join(flask_app.root_path, "templates")
    for fname in os.listdir(template_dir):
        if fname.endswith(".html"):
            # Compiling every template via Jinja environment catches syntax errors
            tmpl = flask_app.jinja_env.get_template(fname)
            assert tmpl is not None


def test_unauthenticated_access_redirects_to_login():
    flask_app = create_app()
    with flask_app.test_client() as client:
        for path in ("/", "/dashboard", "/jobs", "/jobs/create", "/upload", "/results", "/compare", "/reports", "/settings"):
            resp = client.get(path)
            assert resp.status_code == 302
            assert "/login" in resp.headers["Location"]
        api_resp = client.post("/api/upload-resumes")
        assert api_resp.status_code == 401
