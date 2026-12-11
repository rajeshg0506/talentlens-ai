-- AI Resume Screening and Candidate Ranking System
-- MySQL 8.0+ Database Schema

CREATE DATABASE IF NOT EXISTS ai_resume_screening
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ai_resume_screening;

-- 1. Recruiters Table
CREATE TABLE IF NOT EXISTS recruiters (
    recruiter_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(191) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_recruiters_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Jobs Table
CREATE TABLE IF NOT EXISTS jobs (
    job_id INT AUTO_INCREMENT PRIMARY KEY,
    recruiter_id INT NOT NULL,
    job_title VARCHAR(180) NOT NULL,
    company_name VARCHAR(180) NOT NULL,
    job_description TEXT NOT NULL,
    required_skills TEXT NOT NULL,
    preferred_skills TEXT NULL,
    min_experience DECIMAL(4,1) NULL DEFAULT 0.0,
    max_experience DECIMAL(4,1) NULL,
    required_education VARCHAR(120) NULL,
    location VARCHAR(150) NULL,
    employment_type VARCHAR(60) NOT NULL DEFAULT 'Full-time',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_jobs_recruiter (recruiter_id),
    INDEX idx_jobs_created_at (created_at),
    CONSTRAINT fk_jobs_recruiter
        FOREIGN KEY (recruiter_id) REFERENCES recruiters(recruiter_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Candidates Table
CREATE TABLE IF NOT EXISTS candidates (
    candidate_id INT AUTO_INCREMENT PRIMARY KEY,
    candidate_name VARCHAR(180) NULL,
    email VARCHAR(191) NULL,
    phone VARCHAR(40) NULL,
    resume_filename VARCHAR(255) NOT NULL,
    original_filename VARCHAR(255) NULL,
    file_hash CHAR(64) NOT NULL,
    resume_text LONGTEXT NOT NULL,
    extracted_skills TEXT NULL,
    education TEXT NULL,
    experience DECIMAL(4,1) NULL,
    previous_companies TEXT NULL,
    certifications TEXT NULL,
    projects TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_candidates_filename (resume_filename),
    INDEX idx_candidates_file_hash (file_hash),
    INDEX idx_candidates_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Applications Table (Screening Results per Candidate & Job)
CREATE TABLE IF NOT EXISTS applications (
    application_id INT AUTO_INCREMENT PRIMARY KEY,
    candidate_id INT NOT NULL,
    job_id INT NOT NULL,
    similarity_score DECIMAL(5,2) NULL,
    skill_score DECIMAL(5,2) NULL,
    experience_score DECIMAL(5,2) NULL,
    education_score DECIMAL(5,2) NULL,
    final_score DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    matched_skills TEXT NULL,
    missing_skills TEXT NULL,
    preferred_matched_skills TEXT NULL,
    unavailable_criteria TEXT NULL,
    application_status VARCHAR(40) NOT NULL DEFAULT 'New',
    screened_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_application_candidate_job (candidate_id, job_id),
    INDEX idx_applications_job_score (job_id, final_score DESC),
    INDEX idx_applications_status (application_status),
    CONSTRAINT fk_applications_candidate
        FOREIGN KEY (candidate_id) REFERENCES candidates(candidate_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_applications_job
        FOREIGN KEY (job_id) REFERENCES jobs(job_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Application Status History Table
CREATE TABLE IF NOT EXISTS application_status_history (
    history_id INT AUTO_INCREMENT PRIMARY KEY,
    application_id INT NOT NULL,
    old_status VARCHAR(40) NULL,
    new_status VARCHAR(40) NOT NULL,
    changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_status_history_app (application_id, changed_at DESC),
    CONSTRAINT fk_history_application
        FOREIGN KEY (application_id) REFERENCES applications(application_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Recruiter Settings Table (Configurable Scoring Weights)
CREATE TABLE IF NOT EXISTS recruiter_settings (
    setting_id INT AUTO_INCREMENT PRIMARY KEY,
    recruiter_id INT NOT NULL,
    similarity_weight DECIMAL(5,2) NOT NULL DEFAULT 40.00,
    skill_weight DECIMAL(5,2) NOT NULL DEFAULT 35.00,
    experience_weight DECIMAL(5,2) NOT NULL DEFAULT 15.00,
    education_weight DECIMAL(5,2) NOT NULL DEFAULT 10.00,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_settings_recruiter (recruiter_id),
    CONSTRAINT fk_settings_recruiter
        FOREIGN KEY (recruiter_id) REFERENCES recruiters(recruiter_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. ATS Resume Analyses Table (Applicant / Recruiter ATS Reports)
CREATE TABLE IF NOT EXISTS ats_analyses (
    analysis_id INT AUTO_INCREMENT PRIMARY KEY,
    recruiter_id INT NULL,
    job_title VARCHAR(180) NOT NULL,
    company_name VARCHAR(180) NULL,
    job_description LONGTEXT NOT NULL,
    extracted_jd_json LONGTEXT NOT NULL,
    candidate_name VARCHAR(180) NULL,
    candidate_email VARCHAR(191) NULL,
    resume_filename VARCHAR(255) NULL,
    ats_score DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    component_scores_json LONGTEXT NOT NULL,
    keyword_match_json LONGTEXT NOT NULL,
    format_report_json LONGTEXT NOT NULL,
    suggestions_json LONGTEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_ats_created (created_at DESC),
    INDEX idx_ats_recruiter (recruiter_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
