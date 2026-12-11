# AI Resume Screening and Candidate Ranking System

An end-to-end **Machine Learning, Natural Language Processing (NLP), and Full-Stack Flask + MySQL** web application featuring both:
1. **Recruiter Screening & Candidate Ranking Portal** (`/login`, `/dashboard`, `/jobs`, `/results`, `/compare`, `/reports`)
2. **AI-Powered ATS Resume Analyzer for Job Applicants** (`/ats` — 8-step workflow: Home, Job Description Input, Extracted Keywords Editor, Resume Upload, ATS Analysis, Results Dashboard, Improvement Suggestions + Format Checker, and PDF/CSV Report Download)

> **Human-in-the-Loop Guarantee:** All scores are **estimated** ML/ATS compatibility indicators only—not guaranteed scores from commercial ATS platforms. The system never automatically rejects candidates, never uses protected personal attributes in scoring, and never fabricates missing resume information.

---

## Tech Stack

- **Backend:** Python 3, Flask, Werkzeug
- **Database:** MySQL 8.0 (`PyMySQL` with parameterized SQL queries)
- **Machine Learning & NLP:** Scikit-learn (`TfidfVectorizer`, `cosine_similarity`), NLTK (with deterministic fallback), Pandas, NumPy, rule-based skill extraction
- **Resume Parsing:** PyMuPDF (`fitz`) for PDF, `python-docx` for DOCX
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap 5, Chart.js
- **Reporting & Testing:** ReportLab (PDF), Python CSV, Pytest

---

## Project Structure

```
ai_resume_screening/
├── app.py
├── config.py
├── requirements.txt
├── .env.example
├── README.md
├── database/
│   ├── db_connection.py
│   └── schema.sql
├── models/
│   └── matching_engine.py
├── services/
│   ├── ats_score_calculator.py
│   ├── job_description_analyzer.py
│   ├── keyword_extractor.py
│   ├── report_generator.py
│   ├── resume_formatter.py
│   ├── resume_matcher.py
│   ├── resume_parser.py
│   ├── screening_service.py
│   ├── semantic_matcher.py
│   ├── skill_extractor.py
│   ├── skill_matcher.py
│   ├── text_preprocessing.py
│   └── text_preprocessor.py
├── routes/
│   ├── ats_routes.py
│   ├── auth_routes.py
│   ├── candidate_routes.py
│   ├── job_routes.py
│   └── report_routes.py
├── templates/
│   ├── ats/
│   │   ├── base_ats.html
│   │   ├── home.html
│   │   ├── job_input.html
│   │   ├── keywords.html
│   │   ├── upload.html
│   │   ├── analysis.html
│   │   ├── results.html
│   │   ├── suggestions.html
│   │   └── report.html
│   ├── base.html
│   ├── error.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── jobs.html
│   ├── create_job.html
│   ├── job_detail.html
│   ├── upload_resume.html
│   ├── results.html
│   ├── candidate_profile.html
│   ├── comparison.html
│   ├── reports.html
│   └── settings.html
├── static/
│   ├── css/style.css
│   └── js/dashboard.js
├── sample_data/
│   ├── generate_samples.py
│   ├── sample_job_description.txt
│   └── (generated sample PDF/DOCX resumes)
├── uploads/
└── tests/
    ├── test_resume_parser.py
    ├── test_skill_extractor.py
    ├── test_resume_matcher.py
    ├── test_report_generator.py
    ├── test_sample_pipeline.py
    ├── test_templates_and_routes.py
    ├── test_ats_analyzer.py
    ├── test_ats_routes.py
    └── test_app_e2e.py
```

---

## How the Machine Learning & NLP Pipeline Works

1. **Text Extraction & Validation (`services/resume_parser.py`)**
   - Uploaded files are verified by extension (`.pdf`, `.docx`), file size limit, and actual binary magic bytes/internal structure (`%PDF-` + PyMuPDF parse for PDF; `PK` ZIP + `word/document.xml` for DOCX).
   - SHA-256 hashing prevents duplicate uploads for the same job.
   - Extracts candidate name, email, phone, technical skills, education, work experience (explicit years and merged employment date intervals), previous companies, certifications, and projects—without ever inventing missing fields.

2. **Bias-Free Text Preprocessing (`services/text_preprocessing.py`)**
   - Strips personal identifiers (emails, phone numbers, URLs, candidate name tokens) prior to vectorization.
   - Normalizes technical tokens (`C++` → `cpp`, `C#` → `csharp`, `.NET` → `dotnet`, `Scikit-learn` → `scikitlearn`), lowercases, removes noise punctuation, tokenizes, removes English stopwords, and applies lemmatization.

3. **Skill Extraction (`services/skill_extractor.py`)**
   - Uses a configurable dictionary with boundary-safe regex matching and alias resolution (e.g., `sklearn` → `Scikit-learn`, `natural language processing` → `NLP`, `postgres` → `PostgreSQL`), ensuring `Java` does not falsely match `JavaScript` and `C` does not falsely match `CSS`.

4. **TF-IDF Vectorization & Cosine Similarity (`models/matching_engine.py`)**
   - Converts the job description (plus job title and target skills) and all candidate resumes for that job into unigram + bigram TF-IDF vectors (`TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)`).
   - Computes `cosine_similarity` between the job vector and each resume vector, scaled to `0–100`.

5. **Transparent Weighted Scoring (`services/resume_matcher.py`)**
   - Default configurable weights:
     - **Resume & JD Similarity:** `40%`
     - **Required Skills Matching:** `35%`
     - **Experience Matching:** `15%`
     - **Education Matching:** `10%`
   - **Unavailable Criterion Handling:** If a criterion (such as experience or education) is missing from the resume or unspecified in the job, it is marked as **Unavailable** rather than treated as `0`, and remaining available weights are normalized.

6. **ATS Resume Analyzer Pipeline (`/ats` — `ats_score_calculator.py`)**
   - **JD Analysis (`job_description_analyzer.py`, `keyword_extractor.py`):** Groups extracted terms into Mandatory, Preferred, Technical Skills, Soft Skills, Education, Experience, Responsibilities, Tools & Technologies, Action Verbs, and Industry Keywords, with an interactive edit/confirm step before upload.
   - **Keyword & Synonym Matching (`skill_matcher.py`):** Classifies requirements into **Matched** (exact/demonstrated), **Partially Matched** (synonyms like `ML` ↔ `Machine Learning`, `sklearn` ↔ `Scikit-learn`, or phrase overlap), **Related**, and **Missing** (including negation/unrelated-context guards).
   - **Semantic Similarity (`semantic_matcher.py`):** Uses `SentenceTransformer('all-MiniLM-L6-v2')` when installed and cached locally, or automatically falls back to Scikit-learn Concept-Expanded TF-IDF + Character N-Gram Cosine Similarity.
   - **Explainable ATS Weights:** Required Keywords (`35%`), Technical Skills (`25%`), Semantic Similarity (`20%`), Experience (`10%`), Education (`5%`), Resume Formatting (`5%`), normalizing available criteria if experience/education data is absent.
   - **ATS Format Checker (`resume_formatter.py`) & Improvement Engine:** Checks contact info, section headings, readability, tables, and embedded images, and provides honest section-by-section feedback without inventing candidate claims.

---

## Installation & Setup

### 1. Clone the Repository
```bash
git clone https://github.com/rajeshg0506/talentlens-ai.git
cd talentlens-ai
```

### 2. Create and Activate Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and set your MySQL credentials and Flask `SECRET_KEY`:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:
```env
FLASK_APP=app.py
FLASK_ENV=development
SECRET_KEY=your-strong-random-secret-key
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_mysql_password
MYSQL_DATABASE=ai_resume_screening
```

### 4. Initialize the MySQL Database

**Option A — Using MySQL Workbench / CLI:**
Run [database/schema.sql](database/schema.sql) in MySQL Workbench or the MySQL client.

**Option B — Using Python:**
```powershell
.\venv\Scripts\python.exe -c "from database.db_connection import init_database; init_database(); print('Database initialized!')"
```

### 5. Generate Sample Resumes (Optional)

```powershell
.\venv\Scripts\python.exe sample_data\generate_samples.py
```

This creates sample PDF and DOCX resumes inside `sample_data/` to test alongside `sample_data/sample_job_description.txt`.

---

## Running the Application

```powershell
.\venv\Scripts\python.exe app.py
```

Open your browser to `http://127.0.0.1:5000`, register a recruiter account, create a job opening, upload resumes, and explore rankings, candidate profiles, side-by-side comparison, status updates, and CSV/PDF reports.

---

## Running Tests

Run unit tests (offline, no DB required) and E2E integration tests (runs when MySQL is reachable with credentials in `.env`):

```powershell
.\venv\Scripts\pytest.exe -v
```
