"""Recruiter authentication, session protection, and settings routes."""
from functools import wraps
import re
from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from database.db_connection import execute_query, fetch_all, fetch_one
from services.screening_service import get_recruiter_weights, rescore_job_applications

auth_bp = Blueprint("auth", __name__)

EMAIL_VALIDATOR = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")


def login_required(view_func):
    """Protect routes from unauthenticated access."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("recruiter_id"):
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"ok": False, "error": "Authentication required."}), 401
            flash("Please log in to access the recruiter dashboard.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view_func(*args, **kwargs)

    return wrapped


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Register a new HR recruiter account."""
    if session.get("recruiter_id"):
        return redirect(url_for("jobs.dashboard"))

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        errors = []
        if len(name) < 2:
            errors.append("Full name must be at least 2 characters.")
        if not EMAIL_VALIDATOR.match(email):
            errors.append("Please enter a valid email address.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if not errors:
            existing = fetch_one("SELECT recruiter_id FROM recruiters WHERE email = %s", (email,))
            if existing:
                errors.append("An account with this email already exists.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("register.html", form_data={"name": name, "email": email})

        password_hash = generate_password_hash(password)
        res = execute_query(
            "INSERT INTO recruiters (name, email, password_hash) VALUES (%s, %s, %s)",
            (name, email, password_hash),
        )
        recruiter_id = res["lastrowid"]
        execute_query(
            """
            INSERT INTO recruiter_settings
            (recruiter_id, similarity_weight, skill_weight, experience_weight, education_weight)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                recruiter_id,
                Config.DEFAULT_WEIGHTS["similarity"],
                Config.DEFAULT_WEIGHTS["skills"],
                Config.DEFAULT_WEIGHTS["experience"],
                Config.DEFAULT_WEIGHTS["education"],
            ),
        )

        flash("Registration successful! Please log in with your credentials.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html", form_data={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate recruiter and establish protected session."""
    if session.get("recruiter_id"):
        return redirect(url_for("jobs.dashboard"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        recruiter = fetch_one(
            "SELECT recruiter_id, name, email, password_hash FROM recruiters WHERE email = %s",
            (email,),
        )
        if not recruiter or not check_password_hash(recruiter["password_hash"], password):
            flash("Invalid email or password.", "danger")
            return render_template("login.html", email=email)

        session.clear()
        session["recruiter_id"] = recruiter["recruiter_id"]
        session["recruiter_name"] = recruiter["name"]
        session["recruiter_email"] = recruiter["email"]
        flash(f"Welcome back, {recruiter['name']}!", "success")

        next_url = request.args.get("next")
        if next_url and next_url.startswith("/"):
            return redirect(next_url)
        return redirect(url_for("jobs.dashboard"))

    return render_template("login.html", email="")


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    """Log out current recruiter and clear session."""
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    """Manage recruiter profile, password, and configurable ML scoring weights."""
    recruiter_id = session["recruiter_id"]
    recruiter = fetch_one(
        "SELECT recruiter_id, name, email, password_hash, created_at FROM recruiters WHERE recruiter_id = %s",
        (recruiter_id,),
    )
    weights = get_recruiter_weights(recruiter_id)

    if request.method == "POST":
        action = request.form.get("action", "weights")

        if action == "profile":
            new_name = (request.form.get("name") or "").strip()
            if len(new_name) < 2:
                flash("Name must be at least 2 characters.", "danger")
            else:
                execute_query(
                    "UPDATE recruiters SET name = %s WHERE recruiter_id = %s",
                    (new_name, recruiter_id),
                )
                session["recruiter_name"] = new_name
                flash("Profile updated successfully.", "success")
            return redirect(url_for("auth.settings"))

        if action == "password":
            current_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            confirm_pw = request.form.get("confirm_password") or ""

            if not check_password_hash(recruiter["password_hash"], current_pw):
                flash("Current password is incorrect.", "danger")
            elif len(new_pw) < 6:
                flash("New password must be at least 6 characters.", "danger")
            elif new_pw != confirm_pw:
                flash("New passwords do not match.", "danger")
            else:
                execute_query(
                    "UPDATE recruiters SET password_hash = %s WHERE recruiter_id = %s",
                    (generate_password_hash(new_pw), recruiter_id),
                )
                flash("Password changed successfully.", "success")
            return redirect(url_for("auth.settings"))

        if action == "weights":
            try:
                w_sim = float(request.form.get("similarity_weight", 40))
                w_skill = float(request.form.get("skill_weight", 35))
                w_exp = float(request.form.get("experience_weight", 15))
                w_edu = float(request.form.get("education_weight", 10))
            except ValueError:
                flash("Weights must be valid numbers.", "danger")
                return redirect(url_for("auth.settings"))

            if min(w_sim, w_skill, w_exp, w_edu) < 0:
                flash("Weights cannot be negative.", "danger")
                return redirect(url_for("auth.settings"))

            total = round(w_sim + w_skill + w_exp + w_edu, 2)
            if abs(total - 100.0) > 0.01:
                flash(f"Weights must sum to 100% (currently {total}%).", "danger")
                return redirect(url_for("auth.settings"))

            execute_query(
                """
                INSERT INTO recruiter_settings
                (recruiter_id, similarity_weight, skill_weight, experience_weight, education_weight)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    similarity_weight = VALUES(similarity_weight),
                    skill_weight = VALUES(skill_weight),
                    experience_weight = VALUES(experience_weight),
                    education_weight = VALUES(education_weight)
                """,
                (recruiter_id, w_sim, w_skill, w_exp, w_edu),
            )

            rescore_all = request.form.get("rescore_all") == "1"
            updated_count = 0
            if rescore_all:
                jobs = fetch_all("SELECT job_id FROM jobs WHERE recruiter_id = %s", (recruiter_id,))
                for j in jobs:
                    updated_count += rescore_job_applications(j["job_id"], recruiter_id)
                flash(
                    f"Scoring weights saved and {updated_count} candidate application(s) re-scored.",
                    "success",
                )
            else:
                flash("Scoring weights updated successfully.", "success")
            return redirect(url_for("auth.settings"))

        if action == "reset_weights":
            d = Config.DEFAULT_WEIGHTS
            execute_query(
                """
                INSERT INTO recruiter_settings
                (recruiter_id, similarity_weight, skill_weight, experience_weight, education_weight)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    similarity_weight = VALUES(similarity_weight),
                    skill_weight = VALUES(skill_weight),
                    experience_weight = VALUES(experience_weight),
                    education_weight = VALUES(education_weight)
                """,
                (recruiter_id, d["similarity"], d["skills"], d["experience"], d["education"]),
            )
            flash("Scoring weights reset to system defaults (40 / 35 / 15 / 10).", "info")
            return redirect(url_for("auth.settings"))

    return render_template(
        "settings.html",
        recruiter=recruiter,
        weights=weights,
        default_weights=Config.DEFAULT_WEIGHTS,
    )
