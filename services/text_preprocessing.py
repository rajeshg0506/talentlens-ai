"""Compatibility wrapper re-exporting preprocessing utilities from text_preprocessor."""
from services.text_preprocessor import (  # noqa: F401
    CANONICAL_SECTION_MAP,
    FALLBACK_STOPWORDS,
    extract_sentences,
    get_stopwords,
    lemmatize_token,
    preprocess_text,
    split_sections_with_headings,
    strip_personal_identifiers,
    tokenize_text,
)
