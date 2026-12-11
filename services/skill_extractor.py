"""Configurable technical, tool, and soft-skill extraction with synonym & context awareness."""
import re

# Canonical technical skill -> aliases/synonyms (first alias or canonical is exact; others are synonyms)
DEFAULT_SKILL_DICTIONARY = {
    # Programming Languages
    "Python": ["python", "python3", "py"],
    "Java": ["java", "core java", "j2ee"],
    "C": ["c language", "c programming", "ansi c", "c"],
    "C++": ["c++", "cpp"],
    "C#": ["c#", "csharp", "c sharp"],
    "JavaScript": ["javascript", "js", "es6", "ecmascript"],
    "TypeScript": ["typescript", "ts"],
    "Go": ["golang", "go language"],
    "R": ["r programming", "r language", "rstudio"],
    "PHP": ["php"],
    "Scala": ["scala"],
    "Bash": ["bash", "shell scripting", "shell script"],

    # Databases & Query Languages
    "SQL": ["sql", "t-sql", "pl/sql"],
    "MySQL": ["mysql"],
    "PostgreSQL": ["postgresql", "postgres"],
    "SQLite": ["sqlite", "sqlite3"],
    "MongoDB": ["mongodb", "mongo"],
    "Redis": ["redis"],
    "Oracle": ["oracle db", "oracle sql"],
    "NoSQL": ["nosql"],

    # Web & Backend Frameworks
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3"],
    "Bootstrap": ["bootstrap", "bootstrap 5", "bootstrap5"],
    "React": ["react", "reactjs", "react.js"],
    "Angular": ["angular", "angularjs"],
    "Vue.js": ["vue", "vuejs", "vue.js"],
    "Node.js": ["node.js", "nodejs", "node js"],
    "Express.js": ["express", "expressjs", "express.js"],
    "Flask": ["flask"],
    "Django": ["django", "django rest framework", "drf"],
    "FastAPI": ["fastapi"],
    "Spring Boot": ["spring boot", "springboot"],
    "REST API": ["rest api", "restful api", "rest apis", "restful services", "rest"],
    "GraphQL": ["graphql"],

    # Machine Learning, Data Science & NLP
    "Machine Learning": ["machine learning", "ml", "supervised learning", "unsupervised learning"],
    "Deep Learning": ["deep learning", "dl", "neural networks", "cnn", "rnn", "lstm"],
    "NLP": ["nlp", "natural language processing", "text mining", "text classification"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "TensorFlow": ["tensorflow", "tensor flow"],
    "PyTorch": ["pytorch"],
    "Keras": ["keras"],
    "Scikit-learn": ["scikit-learn", "scikit learn", "sklearn"],
    "SciPy": ["scipy"],
    "XGBoost": ["xgboost"],
    "LightGBM": ["lightgbm"],
    "NLTK": ["nltk"],
    "spaCy": ["spacy"],
    "Hugging Face": ["hugging face", "huggingface", "transformers"],
    "Sentence Transformers": ["sentence transformers", "sentence-transformers", "sbert"],
    "OpenCV": ["opencv", "computer vision"],
    "Matplotlib": ["matplotlib"],
    "Seaborn": ["seaborn"],
    "Data Analysis": ["data analysis", "exploratory data analysis", "eda", "data analytics"],
    "Data Visualization": ["data visualization", "chart.js", "plotly"],
    "Power BI": ["power bi", "powerbi"],
    "Tableau": ["tableau"],
    "Statistics": ["statistics", "statistical modeling", "hypothesis testing"],
    "TF-IDF": ["tf-idf", "tfidf"],

    # Cloud, DevOps & Tools
    "AWS": ["aws", "amazon web services", "ec2", "s3", "lambda"],
    "Azure": ["azure", "microsoft azure"],
    "GCP": ["gcp", "google cloud", "google cloud platform"],
    "Git": ["git", "github", "gitlab", "bitbucket"],
    "Docker": ["docker", "dockerfile", "containerization"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Linux": ["linux", "ubuntu", "centos"],
    "CI/CD": ["ci/cd", "cicd", "github actions", "jenkins"],
    "Terraform": ["terraform"],
    "Nginx": ["nginx"],
    "Postman": ["postman"],
    "Jira": ["jira"],
    "VS Code": ["vs code", "visual studio code"],
    "Jupyter": ["jupyter", "jupyter notebook", "jupyterlab"],
    "Pytest": ["pytest", "unit testing", "unittest"],
    "Excel": ["excel", "ms excel", "microsoft excel"],
    "Agile": ["agile", "scrum"],
}

SOFT_SKILL_DICTIONARY = {
    "Communication": ["communication", "verbal communication", "written communication", "interpersonal skills"],
    "Leadership": ["leadership", "team lead", "mentoring", "mentorship"],
    "Teamwork": ["teamwork", "team player", "cross-functional collaboration", "collaborative"],
    "Collaboration": ["collaboration", "collaborate", "stakeholder collaboration"],
    "Problem Solving": ["problem solving", "problem-solving", "troubleshooting", "root cause analysis"],
    "Analytical Thinking": ["analytical thinking", "analytical skills", "critical thinking"],
    "Time Management": ["time management", "prioritization", "deadline driven"],
    "Adaptability": ["adaptability", "fast learner", "quick learner"],
    "Project Management": ["project management", "stakeholder management", "sprint planning"],
    "Presentation": ["presentation skills", "presenting", "storytelling"],
    "Documentation": ["technical documentation", "documentation", "technical writing"],
    "Attention to Detail": ["attention to detail", "detail-oriented", "detail oriented"],
}

TOOLS_CANONICAL_SET = frozenset({
    "Git", "Docker", "Kubernetes", "AWS", "Azure", "GCP", "Linux", "CI/CD",
    "MySQL", "PostgreSQL", "MongoDB", "Redis", "SQLite", "Oracle", "Terraform",
    "Nginx", "Postman", "Jira", "VS Code", "Jupyter", "Pytest", "Excel",
    "Power BI", "Tableau", "Flask", "Django", "FastAPI", "React", "Angular",
    "Vue.js", "Node.js", "Pandas", "NumPy", "TensorFlow", "PyTorch", "Scikit-learn",
    "NLTK", "spaCy", "Hugging Face", "OpenCV",
})

SKILL_RELATED_MAP = {
    "Flask": ["Django", "FastAPI", "REST API", "Python"],
    "Django": ["Flask", "FastAPI", "REST API", "Python"],
    "FastAPI": ["Flask", "Django", "REST API", "Python"],
    "MySQL": ["PostgreSQL", "SQL", "SQLite", "Oracle"],
    "PostgreSQL": ["MySQL", "SQL", "SQLite"],
    "SQL": ["MySQL", "PostgreSQL", "SQLite", "Oracle"],
    "TensorFlow": ["PyTorch", "Keras", "Deep Learning"],
    "PyTorch": ["TensorFlow", "Keras", "Deep Learning"],
    "Scikit-learn": ["Machine Learning", "XGBoost", "LightGBM", "Pandas", "NumPy"],
    "Machine Learning": ["Scikit-learn", "Deep Learning", "XGBoost", "NLP", "Statistics"],
    "Deep Learning": ["TensorFlow", "PyTorch", "Keras", "Machine Learning"],
    "NLP": ["NLTK", "spaCy", "Hugging Face", "Sentence Transformers", "TF-IDF", "Machine Learning"],
    "Sentence Transformers": ["Hugging Face", "NLP", "Deep Learning", "TF-IDF"],
    "AWS": ["Azure", "GCP", "Docker", "Kubernetes"],
    "Azure": ["AWS", "GCP", "Docker"],
    "GCP": ["AWS", "Azure", "Docker"],
    "Docker": ["Kubernetes", "CI/CD", "Linux", "AWS"],
    "Kubernetes": ["Docker", "CI/CD", "AWS", "GCP"],
    "React": ["JavaScript", "TypeScript", "Angular", "Vue.js", "HTML", "CSS"],
    "JavaScript": ["TypeScript", "React", "Node.js", "HTML", "CSS"],
    "Pandas": ["NumPy", "Data Analysis", "Python", "SQL"],
    "Data Analysis": ["Pandas", "NumPy", "SQL", "Power BI", "Tableau", "Statistics"],
    "Power BI": ["Tableau", "Data Visualization", "Data Analysis", "Excel"],
    "Tableau": ["Power BI", "Data Visualization", "Data Analysis"],
}

_NEGATION_PREFIXES = (
    "no experience in ", "no experience with ", "lack of ", "without ",
    "not proficient in ", "never used ", "no knowledge of ",
)

_UNRELATED_PHRASES = (
    "monty python", "java coffee", "coffee java", "agile dog",
    "rust belt", "communications company", "telecommunications",
    "azure sky", "docker pants",
)


def _compile_alias_patterns(skill_dict: dict[str, list[str]]) -> list[tuple[str, list[tuple[str, re.Pattern]]]]:
    """Compile boundary-safe regex patterns preserving alias string for exact-vs-synonym tracking."""
    compiled = []
    for canonical, aliases in skill_dict.items():
        patterns = []
        for alias in aliases:
            escaped = re.escape(alias.lower())
            pattern = re.compile(rf"(?<![a-z0-9_+#.]){escaped}(?![a-z0-9_+#]|\.[a-z0-9])", re.IGNORECASE)
            patterns.append((alias, pattern))
        compiled.append((canonical, patterns))
    return compiled


_COMPILED_DEFAULT_PATTERNS = _compile_alias_patterns(DEFAULT_SKILL_DICTIONARY)
_COMPILED_SOFT_PATTERNS = _compile_alias_patterns(SOFT_SKILL_DICTIONARY)

_LOWER_TO_CANONICAL = {
    alias.lower(): canonical
    for d in (DEFAULT_SKILL_DICTIONARY, SOFT_SKILL_DICTIONARY)
    for canonical, aliases in d.items()
    for alias in [canonical, *aliases]
}


def _is_valid_match_context(text: str, start_idx: int, end_idx: int) -> bool:
    """
    Verify a matched skill token is not negated ('no experience in Docker')
    or located inside an unrelated idiom ('Monty Python', 'java coffee').
    """
    window_start = max(0, start_idx - 40)
    window_end = min(len(text), end_idx + 30)
    prefix = text[window_start:start_idx].lower()
    full_window = text[window_start:window_end].lower()

    if any(neg in prefix for neg in _NEGATION_PREFIXES):
        return False

    for unrel in _UNRELATED_PHRASES:
        for um in re.finditer(re.escape(unrel), full_window):
            u_abs_start = window_start + um.start()
            u_abs_end = window_start + um.end()
            if start_idx >= u_abs_start and end_idx <= u_abs_end:
                return False
    return True


def normalize_skill_name(skill: str, custom_dict: dict[str, list[str]] = None) -> str:
    """Map a skill string or alias to its canonical name if known, else return cleaned input."""
    cleaned = re.sub(r"\s+", " ", (skill or "").strip())
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if custom_dict:
        for canonical, aliases in custom_dict.items():
            if lowered == canonical.lower() or lowered in {a.lower() for a in aliases}:
                return canonical
    return _LOWER_TO_CANONICAL.get(lowered, cleaned)


def parse_skill_list(raw_skills: str | list[str], custom_dict: dict[str, list[str]] = None) -> list[str]:
    """Parse comma/semicolon/newline-separated skill strings into a deduplicated canonical list."""
    if not raw_skills:
        return []
    if isinstance(raw_skills, str):
        parts = re.split(r"[,;\n|]+", raw_skills)
    else:
        parts = list(raw_skills)

    seen = set()
    result = []
    for part in parts:
        canonical = normalize_skill_name(part, custom_dict=custom_dict)
        if canonical and canonical.lower() not in seen:
            seen.add(canonical.lower())
            result.append(canonical)
    return result


def extract_skills(text: str, custom_dict: dict[str, list[str]] = None) -> list[str]:
    """
    Extract technical skills from text using the configurable skill dictionary
    with boundary-safe and context-aware matching.
    """
    if not text or not isinstance(text, str):
        return []

    compiled = (
        _compile_alias_patterns(custom_dict)
        if custom_dict is not None
        else _COMPILED_DEFAULT_PATTERNS
    )

    found = []
    seen = set()
    for canonical, patterns in compiled:
        for _, pattern in patterns:
            matched_valid = False
            for m in pattern.finditer(text):
                if _is_valid_match_context(text, m.start(), m.end()):
                    matched_valid = True
                    break
            if matched_valid:
                if canonical.lower() not in seen:
                    seen.add(canonical.lower())
                    found.append(canonical)
                break

    return found


def extract_soft_skills(text: str) -> list[str]:
    """Extract soft skills from text with context validation."""
    if not text or not isinstance(text, str):
        return []
    found = []
    seen = set()
    for canonical, patterns in _COMPILED_SOFT_PATTERNS:
        for _, pattern in patterns:
            if any(_is_valid_match_context(text, m.start(), m.end()) for m in pattern.finditer(text)):
                if canonical.lower() not in seen:
                    seen.add(canonical.lower())
                    found.append(canonical)
                break
    return found


def extract_tools(text: str) -> list[str]:
    """Extract recognized tools, platforms, and frameworks from text."""
    tech_skills = extract_skills(text)
    return [s for s in tech_skills if s in TOOLS_CANONICAL_SET]


def extract_skills_with_match_type(text: str) -> dict:
    """
    Extract technical skills while distinguishing exact canonical matches
    from synonym/abbreviation matches (e.g. 'ML' -> 'Machine Learning') and negated mentions.
    """
    if not text or not isinstance(text, str):
        return {"exact": [], "synonym": [], "negated": [], "soft_skills": [], "tools": []}

    exact = []
    synonym = []
    negated = []

    for canonical, patterns in _COMPILED_DEFAULT_PATTERNS:
        canon_lower = canonical.lower()
        found_exact = False
        found_synonym = False
        found_negated = False

        for alias, pattern in patterns:
            for m in pattern.finditer(text):
                if _is_valid_match_context(text, m.start(), m.end()):
                    if alias.lower() == canon_lower or m.group(0).lower() == canon_lower:
                        found_exact = True
                    else:
                        found_synonym = True
                else:
                    found_negated = True

        if found_exact:
            exact.append(canonical)
        elif found_synonym:
            synonym.append(canonical)
        elif found_negated:
            negated.append(canonical)

    soft = extract_soft_skills(text)
    all_valid = exact + synonym
    tools = [s for s in all_valid if s in TOOLS_CANONICAL_SET]
    return {
        "exact": exact,
        "synonym": synonym,
        "negated": negated,
        "soft_skills": soft,
        "tools": tools,
    }
