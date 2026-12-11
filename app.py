"""Main Flask application entry point."""
import os
from flask import Flask, jsonify, render_template, session

from config import Config
from database.db_connection import check_db_health
from routes.ats_routes import ats_bp
from routes.auth_routes import auth_bp
from routes.candidate_routes import candidates_bp
from routes.job_routes import jobs_bp
from routes.report_routes import reports_bp


def create_app(config_object=Config) -> Flask:
    """Application factory creating and configuring the Flask app."""
    app = Flask(__name__)
    app.config.from_object(config_object)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    app.register_blueprint(auth_bp)
    app.register_blueprint(jobs_bp)
    app.register_blueprint(candidates_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(ats_bp)

    @app.context_processor
    def inject_globals():
        return {
            "current_recruiter_name": session.get("recruiter_name"),
            "current_recruiter_email": session.get("recruiter_email"),
            "app_statuses": app.config.get("APPLICATION_STATUSES", []),
        }

    @app.route("/health")
    def health():
        db_ok = check_db_health(config_object)
        return jsonify({"status": "ok" if db_ok else "degraded", "database": db_ok}), (200 if db_ok else 503)

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", code=404, message="The requested page could not be found."), 404

    @app.errorhandler(413)
    def payload_too_large(error):
        return jsonify({"ok": False, "error": "Uploaded batch exceeds the maximum allowed request size."}), 413

    @app.errorhandler(500)
    def server_error(error):
        return render_template("error.html", code=500, message="An unexpected server error occurred. Please try again."), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
