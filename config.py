"""Application configuration module."""
import os
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    """Base configuration loaded from environment variables with safe defaults."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-in-production")

    # MySQL configuration
    MYSQL_HOST = os.environ.get("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.environ.get("MYSQL_DATABASE", "ai_resume_screening")

    # File upload settings
    UPLOAD_FOLDER = os.path.join(BASE_DIR, os.environ.get("UPLOAD_FOLDER", "uploads"))
    MAX_FILE_SIZE_MB = int(os.environ.get("MAX_CONTENT_LENGTH_MB", "5"))
    MAX_CONTENT_LENGTH = MAX_FILE_SIZE_MB * 1024 * 1024 * 10  # Allow batch uploads up to 10x single-file limit
    MAX_SINGLE_FILE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
    ALLOWED_EXTENSIONS = {"pdf", "docx"}

    # Default ML scoring weights (percentage points totaling 100)
    DEFAULT_WEIGHTS = {
        "similarity": float(os.environ.get("WEIGHT_SIMILARITY", "40")),
        "skills": float(os.environ.get("WEIGHT_SKILLS", "35")),
        "experience": float(os.environ.get("WEIGHT_EXPERIENCE", "15")),
        "education": float(os.environ.get("WEIGHT_EDUCATION", "10")),
    }

    # ATS Resume Analyzer default scoring weights (totaling 100)
    ATS_DEFAULT_WEIGHTS = {
        "required_keywords": float(os.environ.get("ATS_WEIGHT_KEYWORDS", "35")),
        "technical_skills": float(os.environ.get("ATS_WEIGHT_SKILLS", "25")),
        "semantic_similarity": float(os.environ.get("ATS_WEIGHT_SEMANTIC", "20")),
        "experience": float(os.environ.get("ATS_WEIGHT_EXPERIENCE", "10")),
        "education": float(os.environ.get("ATS_WEIGHT_EDUCATION", "5")),
        "formatting": float(os.environ.get("ATS_WEIGHT_FORMATTING", "5")),
    }

    # Valid candidate application statuses
    APPLICATION_STATUSES = [
        "New",
        "Under Review",
        "Shortlisted",
        "Interview Scheduled",
        "Selected",
        "Rejected",
    ]

    # Sample data directory
    SAMPLE_DATA_FOLDER = os.path.join(BASE_DIR, "sample_data")

    # Session cookie hardening
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"


class TestConfig(Config):
    """Testing configuration."""

    TESTING = True
    MYSQL_DATABASE = os.environ.get("MYSQL_TEST_DATABASE", "ai_resume_screening_test")
