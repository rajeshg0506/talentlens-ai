"""Semantic similarity engine supporting Sentence Transformers with Scikit-learn concept-expanded TF-IDF fallback."""
import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from services.text_preprocessor import preprocess_text

_SYNONYM_EXPANSIONS = [
    (r"\bml\b", "ml machine learning"),
    (r"\bdl\b", "dl deep learning neural network"),
    (r"\bnlp\b", "nlp natural language processing text mining"),
    (r"\bai\b", "ai artificial intelligence machine learning"),
    (r"\bk8s\b", "k8s kubernetes container orchestration"),
    (r"\bcicd\b", "cicd continuous integration continuous deployment"),
    (r"\brest\b", "rest restful api web service"),
    (r"\bpostgres\b", "postgres postgresql sql database"),
    (r"\bmysql\b", "mysql sql relational database"),
    (r"\bsklearn\b", "sklearn scikitlearn machine learning"),
    (r"\bscikitlearn\b", "scikitlearn machine learning python"),
    (r"\baws\b", "aws amazon web services cloud"),
    (r"\bgcp\b", "gcp google cloud platform"),
    (r"\bfrontend\b", "frontend ui client web javascript html css"),
    (r"\bbackend\b", "backend server api database"),
]

_ST_MODEL = None
_ST_ATTEMPTED = False


def _try_load_sentence_transformer():
    """Lazily attempt to load SentenceTransformer if installed and locally cached."""
    global _ST_MODEL, _ST_ATTEMPTED
    if _ST_ATTEMPTED:
        return _ST_MODEL
    _ST_ATTEMPTED = True
    try:
        from sentence_transformers import SentenceTransformer
        _ST_MODEL = SentenceTransformer("all-MiniLM-L6-v2", local_files_only=True)
    except Exception:
        _ST_MODEL = None
    return _ST_MODEL


def _expand_concepts(clean_text: str) -> str:
    """Enrich preprocessed text with canonical domain concepts to improve semantic recall."""
    expanded = clean_text
    for pattern, replacement in _SYNONYM_EXPANSIONS:
        expanded = re.sub(pattern, replacement, expanded)
    return expanded


def compute_semantic_similarity(
    job_text: str,
    resume_text: str,
    candidate_name: str = None,
) -> dict:
    """
    Compute semantic similarity (0-100) between job description and resume text
    after stripping personal identifiers.

    Uses Sentence Transformers ('all-MiniLM-L6-v2') if available; otherwise uses
    Scikit-learn concept-expanded word/bigram TF-IDF + character n-gram cosine similarity.
    """
    clean_job = preprocess_text(job_text or "", strip_pii=False)
    clean_resume = preprocess_text(resume_text or "", strip_pii=True, candidate_name=candidate_name)

    if not clean_job or not clean_resume:
        return {
            "score": None,
            "tfidf_cosine_score": None,
            "backend": "Unavailable (empty text)",
        }

    # Always compute standard Scikit-learn TF-IDF cosine similarity for transparency
    word_vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)
    word_mat = word_vec.fit_transform([clean_job, clean_resume])
    tfidf_cos = float(np.clip(cosine_similarity(word_mat[0:1], word_mat[1:2])[0][0], 0.0, 1.0))
    tfidf_pct = round(tfidf_cos * 100.0, 2)

    # Primary: Sentence Transformers if locally available
    st_model = _try_load_sentence_transformer()
    if st_model is not None:
        try:
            from sentence_transformers import util
            emb_job = st_model.encode(job_text[:4000], convert_to_tensor=True)
            emb_res = st_model.encode(clean_resume[:4000], convert_to_tensor=True)
            sim_val = float(np.clip(float(util.cos_sim(emb_job, emb_res)[0][0]), 0.0, 1.0))
            return {
                "score": round(sim_val * 100.0, 2),
                "tfidf_cosine_score": tfidf_pct,
                "backend": "Sentence Transformers (all-MiniLM-L6-v2)",
            }
        except Exception:
            pass

    # Fallback: Concept-expanded Word TF-IDF + Character N-gram Semantic Cosine Similarity
    exp_job = _expand_concepts(clean_job)
    exp_resume = _expand_concepts(clean_resume)

    exp_vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)
    exp_mat = exp_vec.fit_transform([exp_job, exp_resume])
    exp_cos = float(np.clip(cosine_similarity(exp_mat[0:1], exp_mat[1:2])[0][0], 0.0, 1.0))

    char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)
    char_mat = char_vec.fit_transform([clean_job, clean_resume])
    char_cos = float(np.clip(cosine_similarity(char_mat[0:1], char_mat[1:2])[0][0], 0.0, 1.0))

    blended = (0.65 * exp_cos) + (0.35 * char_cos)
    return {
        "score": round(float(np.clip(blended, 0.0, 1.0)) * 100.0, 2),
        "tfidf_cosine_score": tfidf_pct,
        "backend": "Scikit-learn Concept-Expanded TF-IDF + Char-Ngram Cosine",
    }
