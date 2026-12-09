"""Configurable rule-based & NLP skill extraction module."""
import re

# Canonical skill -> list of matched aliases/synonyms (case-insensitive)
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
    "Pytest": ["pytest", "unit testing", "unittest"],
    "Excel": ["excel", "ms excel", "microsoft excel"],
    "Agile": ["agile", "scrum", "jira"],
}


def _compile_alias_patterns(skill_dict: dict[str, list[str]]) -> list[tuple[str, list[re.Pattern]]]:
    """Compile boundary-safe regex patterns for each canonical skill."""
    compiled = []
    for canonical, aliases in skill_dict.items():
        patterns = []
        for alias in aliases:
            escaped = re.escape(alias.lower())
            # Use strict token boundaries so 'c' doesn't match 'css' and 'java' doesn't match 'javascript',
            # while still matching skills followed by sentence punctuation like 'Scikit-learn.'
            pattern = re.compile(rf"(?<![a-z0-9_+#.]){escaped}(?![a-z0-9_+#]|\.[a-z0-9])", re.IGNORECASE)
            patterns.append(pattern)
        compiled.append((canonical, patterns))
    return compiled


_COMPILED_DEFAULT_PATTERNS = _compile_alias_patterns(DEFAULT_SKILL_DICTIONARY)
_LOWER_TO_CANONICAL = {
    alias.lower(): canonical
    for canonical, aliases in DEFAULT_SKILL_DICTIONARY.items()
    for alias in [canonical, *aliases]
}


def normalize_skill_name(skill: str, custom_dict: dict[str, list[str]] = None) -> str:
    """Map a skill string or alias to its canonical name if known, else clean title/original."""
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
    Extract technical skills from text using the configurable skill dictionary.
    Returns a sorted/consistent deduplicated list of canonical skill names.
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
        for pattern in patterns:
            if pattern.search(text):
                if canonical.lower() not in seen:
                    seen.add(canonical.lower())
                    found.append(canonical)
                break

    return found
