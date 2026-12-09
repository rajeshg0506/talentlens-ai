"""Core Scikit-learn TF-IDF & Cosine Similarity matching engine."""
from typing import Iterable
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from services.text_preprocessing import preprocess_text


def compute_tfidf_cosine_similarity(
    job_text: str,
    resume_texts: Iterable[str],
    candidate_names: Iterable[str | None] = None,
) -> list[float | None]:
    """
    Compute TF-IDF cosine similarity (0-100 scale) between a job text
    and one or more resume texts using Scikit-learn.

    Personal identifiers (emails, phones, URLs, candidate names) are stripped
    before vectorization so they never influence ranking.
    Returns None for any resume whose preprocessed text is empty.
    """
    resume_list = list(resume_texts)
    if not resume_list:
        return []

    names_list = list(candidate_names) if candidate_names is not None else [None] * len(resume_list)

    clean_job = preprocess_text(job_text or "", strip_pii=False)
    clean_resumes = [
        preprocess_text(txt or "", strip_pii=True, candidate_name=name)
        for txt, name in zip(resume_list, names_list)
    ]

    if not clean_job:
        return [None for _ in clean_resumes]

    valid_indices = [idx for idx, txt in enumerate(clean_resumes) if txt]
    results: list[float | None] = [None] * len(clean_resumes)
    if not valid_indices:
        return results

    corpus = [clean_job] + [clean_resumes[i] for i in valid_indices]
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=1,
        sublinear_tf=True,
    )
    tfidf_matrix = vectorizer.fit_transform(corpus)
    job_vec = tfidf_matrix[0:1]
    resume_vecs = tfidf_matrix[1:]
    sims = cosine_similarity(job_vec, resume_vecs).flatten()

    for pos, orig_idx in enumerate(valid_indices):
        val = float(np.clip(sims[pos], 0.0, 1.0))
        results[orig_idx] = round(val * 100.0, 2)

    return results


def calculate_weighted_score(
    component_scores: dict[str, float | None],
    weights: dict[str, float],
) -> tuple[float, list[str], dict[str, float]]:
    """
    Compute normalized weighted score (0-100) across available criteria.

    If a criterion score is None (missing/unavailable), it is excluded from
    the denominator instead of being treated as zero, and listed in
    `unavailable_criteria`.
    """
    criteria = ("similarity", "skills", "experience", "education")
    unavailable = []
    available_weight_sum = 0.0
    weighted_sum = 0.0

    for key in criteria:
        score = component_scores.get(key)
        w = max(0.0, float(weights.get(key, 0.0)))
        if score is None:
            unavailable.append(key)
        else:
            available_weight_sum += w
            weighted_sum += float(score) * w

    if available_weight_sum <= 0.0:
        return 0.0, unavailable, {k: 0.0 for k in criteria}

    final_score = round(float(np.clip(weighted_sum / available_weight_sum, 0.0, 100.0)), 2)
    effective_weights = {
        k: (0.0 if component_scores.get(k) is None else round((max(0.0, float(weights.get(k, 0.0))) / available_weight_sum) * 100.0, 2))
        for k in criteria
    }
    return final_score, unavailable, effective_weights
