"""Text preprocessing and section-splitting utilities for NLP, TF-IDF, and ATS matching."""
import re

# Built-in fallback English stopwords (used if NLTK corpus is unavailable)
FALLBACK_STOPWORDS = frozenset({
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "aren't", "as", "at", "be", "because", "been", "before", "being",
    "below", "between", "both", "but", "by", "can", "can't", "cannot", "could",
    "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't", "down",
    "during", "each", "few", "for", "from", "further", "had", "hadn't", "has",
    "hasn't", "have", "haven't", "having", "he", "he'd", "he'll", "he's", "her",
    "here", "here's", "hers", "herself", "him", "himself", "his", "how", "how's",
    "i", "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't", "it",
    "it's", "its", "itself", "let's", "me", "more", "most", "mustn't", "my",
    "myself", "no", "nor", "not", "of", "off", "on", "once", "only", "or",
    "other", "ought", "our", "ours", "ourselves", "out", "over", "own", "same",
    "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so",
    "some", "such", "than", "that", "that's", "the", "their", "theirs", "them",
    "themselves", "then", "there", "there's", "these", "they", "they'd", "they'll",
    "they're", "they've", "this", "those", "through", "to", "too", "under",
    "until", "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're",
    "we've", "were", "weren't", "what", "what's", "when", "when's", "where",
    "where's", "which", "while", "who", "who's", "whom", "why", "why's", "with",
    "won't", "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've",
    "your", "yours", "yourself", "yourselves", "also", "using", "used", "use",
    "within", "across", "including", "related", "various", "well", "etc"
})

_TECH_TOKEN_REPLACEMENTS = [
    (r"\bc\+\+\b", " cpp "),
    (r"(?<![a-z0-9])c\+\+(?![a-z0-9])", " cpp "),
    (r"(?<![a-z0-9])c#(?![a-z0-9])", " csharp "),
    (r"(?<![a-z0-9])\.net(?![a-z0-9])", " dotnet "),
    (r"\bnode\.js\b", " nodejs "),
    (r"\bnext\.js\b", " nextjs "),
    (r"\bvue\.js\b", " vuejs "),
    (r"\bexpress\.js\b", " expressjs "),
    (r"\bscikit-learn\b", " scikitlearn "),
    (r"\bscikit learn\b", " scikitlearn "),
    (r"\bci/cd\b", " cicd "),
    (r"\btf-idf\b", " tfidf "),
]

_PROTECTED_TECH_TERMS = frozenset({
    "cpp", "csharp", "dotnet", "nodejs", "nextjs", "vuejs", "expressjs",
    "scikitlearn", "cicd", "tfidf", "pandas", "numpy", "flask", "django",
    "aws", "azure", "mysql", "postgres", "postgresql", "css", "html", "sql",
    "nlp", "keras", "tensorflow", "pytorch", "devops", "kubernetes", "docker",
    "linux", "analytics", "analysis", "statistics", "business", "process", "systems",
})

CANONICAL_SECTION_MAP = {
    "summary": "summary",
    "professional summary": "summary",
    "executive summary": "summary",
    "objective": "summary",
    "career objective": "summary",
    "profile": "summary",
    "about me": "summary",
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment": "experience",
    "employment history": "experience",
    "work history": "experience",
    "career history": "experience",
    "education": "education",
    "academic background": "education",
    "educational qualifications": "education",
    "qualifications": "education",
    "skills": "skills",
    "technical skills": "skills",
    "core competencies": "skills",
    "key skills": "skills",
    "skills & tools": "skills",
    "technologies": "skills",
    "projects": "projects",
    "key projects": "projects",
    "academic projects": "projects",
    "personal projects": "projects",
    "certifications": "certifications",
    "certificates": "certifications",
    "licenses": "certifications",
    "licenses & certifications": "certifications",
    "achievements": "achievements",
    "awards": "achievements",
    "publications": "publications",
    "languages": "languages",
    "interests": "interests",
    "references": "references",
    "declaration": "declaration",
}

_NLTK_STOPWORDS = None
_NLTK_LEMMATIZER = None
_NLTK_CHECKED = False


def _init_nltk():
    """Lazily load NLTK stopwords and WordNetLemmatizer if local corpora exist."""
    global _NLTK_STOPWORDS, _NLTK_LEMMATIZER, _NLTK_CHECKED
    if _NLTK_CHECKED:
        return
    _NLTK_CHECKED = True
    try:
        from nltk.corpus import stopwords
        _NLTK_STOPWORDS = set(stopwords.words("english"))
    except Exception:
        _NLTK_STOPWORDS = None

    try:
        from nltk.stem import WordNetLemmatizer
        lemmatizer = WordNetLemmatizer()
        lemmatizer.lemmatize("testing")
        _NLTK_LEMMATIZER = lemmatizer
    except Exception:
        _NLTK_LEMMATIZER = None


def get_stopwords():
    """Return active stopword set (NLTK if available, else fallback)."""
    _init_nltk()
    return _NLTK_STOPWORDS if _NLTK_STOPWORDS is not None else FALLBACK_STOPWORDS


def _fallback_lemmatize(token: str) -> str:
    """Lightweight deterministic fallback lemmatizer preserving technical terms."""
    if len(token) <= 3 or token in _PROTECTED_TECH_TERMS:
        return token
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("ing") and len(token) > 5:
        stem = token[:-3]
        if len(stem) >= 2 and stem[-1] == stem[-2]:
            stem = stem[:-1]
        return stem
    if token.endswith("ed") and len(token) > 4:
        stem = token[:-2]
        if len(stem) >= 2 and stem[-1] == stem[-2]:
            stem = stem[:-1]
        return stem
    if token.endswith("s") and not token.endswith(("ss", "us", "is", "as")) and len(token) > 4:
        return token[:-1]
    return token


def lemmatize_token(token: str) -> str:
    """Lemmatize a single token using WordNet or deterministic fallback."""
    if token in _PROTECTED_TECH_TERMS:
        return token
    _init_nltk()
    if _NLTK_LEMMATIZER is not None:
        try:
            lemma = _NLTK_LEMMATIZER.lemmatize(token, pos="v")
            if lemma == token:
                lemma = _NLTK_LEMMATIZER.lemmatize(token, pos="n")
            return lemma
        except Exception:
            pass
    return _fallback_lemmatize(token)


def strip_personal_identifiers(text: str, candidate_name: str = None) -> str:
    """
    Remove contact details and optional candidate name before ML feature extraction
    so personal identifiers never influence similarity or ranking scores.
    """
    if not text:
        return ""
    cleaned = text
    cleaned = re.sub(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", " ", cleaned)
    cleaned = re.sub(r"https?://\S+|www\.\S+|linkedin\.com/\S+|github\.com/\S+", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?:\+?\d{1,3}[\s.\-]?)?(?:\(?\d{3}\)?[\s.\-]?)\d{3}[\s.\-]?\d{4}", " ", cleaned)

    if candidate_name:
        for part in candidate_name.split():
            part_clean = re.sub(r"[^a-zA-Z]", "", part)
            if len(part_clean) >= 2:
                cleaned = re.sub(rf"\b{re.escape(part_clean)}\b", " ", cleaned, flags=re.IGNORECASE)

    return cleaned


def tokenize_text(text: str) -> list[str]:
    """Tokenize text into alphanumeric/word tokens after normalization."""
    if not text:
        return []
    return re.findall(r"[a-z0-9]+", text.lower())


def extract_sentences(text: str) -> list[str]:
    """Split text into clean non-empty sentences or bullet lines."""
    if not text:
        return []
    raw_chunks = re.split(r"[\n\r]+|(?<=[.!?])\s+", text)
    return [chunk.strip(" \t•-*–—") for chunk in raw_chunks if chunk and len(chunk.strip(" \t•-*–—")) >= 4]


def split_sections_with_headings(text: str) -> dict:
    """
    Split resume text into canonical sections while also recording raw heading strings
    and casing styles for ATS format analysis.
    """
    sections: dict[str, list[str]] = {"_header": []}
    raw_headings: list[str] = []
    current = "_header"

    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        normalized = re.sub(r"[:\-–—_]+$", "", line).strip().lower()
        if len(normalized) <= 45 and normalized in CANONICAL_SECTION_MAP:
            raw_headings.append(line)
            current = CANONICAL_SECTION_MAP[normalized]
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)

    return {"sections": sections, "raw_headings": raw_headings}


def preprocess_text(
    text: str,
    remove_stopwords: bool = True,
    lemmatize: bool = True,
    strip_pii: bool = True,
    candidate_name: str = None,
) -> str:
    """
    Clean and normalize text for TF-IDF vectorization and NLP extraction:
    1. Optionally strip PII/contact identifiers.
    2. Lowercase and normalize special tech tokens (C++, C#, .NET, CI/CD, etc.).
    3. Remove unnecessary special characters and extra whitespace.
    4. Tokenize text.
    5. Remove stop words.
    6. Lemmatize tokens.
    """
    if not text or not isinstance(text, str):
        return ""

    working = strip_personal_identifiers(text, candidate_name=candidate_name) if strip_pii else text
    working = working.lower()

    for pattern, replacement in _TECH_TOKEN_REPLACEMENTS:
        working = re.sub(pattern, replacement, working)

    working = re.sub(r"[^a-z0-9\s]", " ", working)
    working = re.sub(r"\s+", " ", working).strip()

    tokens = tokenize_text(working)
    stop_words = get_stopwords() if remove_stopwords else set()

    processed_tokens = []
    for tok in tokens:
        if remove_stopwords and tok in stop_words:
            continue
        if len(tok) == 1 and tok not in {"c", "r"}:
            continue
        if lemmatize:
            tok = lemmatize_token(tok)
        processed_tokens.append(tok)

    return " ".join(processed_tokens)
