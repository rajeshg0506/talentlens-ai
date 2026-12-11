"""NLP-based keyword, action verb, and domain keyphrase extraction."""
import re
from collections import Counter
from sklearn.feature_extraction.text import TfidfVectorizer

from services.text_preprocessor import get_stopwords, preprocess_text

ACTION_VERBS = frozenset({
    "analyze", "architect", "automate", "build", "collaborate", "configure",
    "create", "debug", "deliver", "deploy", "design", "develop", "drive",
    "engineer", "enhance", "evaluate", "execute", "extract", "implement",
    "improve", "integrate", "launch", "lead", "maintain", "manage", "mentor",
    "migrate", "model", "monitor", "optimize", "orchestrate", "parse",
    "preprocess", "prototype", "publish", "refactor", "research", "scale",
    "screen", "secure", "streamline", "test", "train", "troubleshoot", "validate",
})

_GENERIC_JD_NOISE = frozenset({
    "job", "role", "position", "candidate", "applicant", "company", "team",
    "work", "working", "year", "years", "experience", "ability", "strong",
    "good", "excellent", "knowledge", "understanding", "skill", "skills",
    "required", "preferred", "must", "plus", "minimum", "degree", "bachelor",
    "master", "responsibilities", "requirements", "qualifications", "looking",
    "seeking", "join", "opportunity", "equal", "employer", "salary", "benefits",
})


def extract_action_verbs(text: str) -> list[str]:
    """Extract distinct domain-relevant action verbs present in the text."""
    if not text:
        return []
    cleaned = preprocess_text(text, remove_stopwords=True, lemmatize=True, strip_pii=False)
    tokens = cleaned.split()
    seen = set()
    found = []
    for tok in tokens:
        if tok in ACTION_VERBS and tok not in seen:
            seen.add(tok)
            found.append(tok)
    return found


def extract_keywords_nlp(text: str, top_n: int = 25) -> list[str]:
    """
    Extract ranked unigram and bigram industry/domain keywords using TF-IDF
    scoring over sentences/lines after stopword filtering and lemmatization.
    """
    if not text or not text.strip():
        return []

    raw_lines = [line.strip() for line in re.split(r"[\n.!?]+", text) if len(line.strip()) > 3]
    docs = [preprocess_text(line, strip_pii=False) for line in raw_lines]
    docs = [d for d in docs if d]
    if not docs:
        return []

    stop_words = get_stopwords() | _GENERIC_JD_NOISE
    try:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=120)
        matrix = vectorizer.fit_transform(docs)
        terms = vectorizer.get_feature_names_out()
        scores = matrix.sum(axis=0).A1
        ranked_pairs = sorted(zip(terms, scores), key=lambda x: x[1], reverse=True)
    except ValueError:
        counts = Counter(" ".join(docs).split())
        ranked_pairs = counts.most_common(top_n * 2)

    keywords = []
    seen = set()
    for term, _ in ranked_pairs:
        words = term.split()
        if all(w in stop_words or w.isdigit() for w in words):
            continue
        if len(words) == 1 and (len(words[0]) < 2 or words[0] in stop_words):
            continue
        if len(words) == 2 and (words[0] in stop_words and words[1] in stop_words):
            continue
        if term not in seen:
            seen.add(term)
            keywords.append(term)
        if len(keywords) >= top_n:
            break
    return keywords
