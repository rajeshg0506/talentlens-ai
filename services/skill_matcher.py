"""ATS Keyword & Skill Matching Engine classifying Exact, Synonym/Partial, Related, and Missing keywords."""
from services.skill_extractor import (
    SKILL_RELATED_MAP,
    extract_skills_with_match_type,
    normalize_skill_name,
)
from services.text_preprocessor import preprocess_text


def _keyword_in_clean_text(keyword: str, clean_resume_tokens: set[str], clean_resume_str: str) -> bool:
    """Check if a multi-word or single-word keyword appears in preprocessed resume text."""
    kw_clean = preprocess_text(keyword, remove_stopwords=True, lemmatize=True, strip_pii=False)
    if not kw_clean:
        return False
    kw_tokens = kw_clean.split()
    if len(kw_tokens) == 1:
        return kw_tokens[0] in clean_resume_tokens
    if kw_clean in clean_resume_str:
        return True
    # Partial phrase coverage check handled separately
    return False


def _partial_phrase_overlap(keyword: str, clean_resume_tokens: set[str]) -> bool:
    """Detect partial overlap for multi-word industry phrases (e.g. >= 50% meaningful tokens)."""
    kw_clean = preprocess_text(keyword, remove_stopwords=True, lemmatize=True, strip_pii=False)
    kw_tokens = [t for t in kw_clean.split() if len(t) >= 2]
    if len(kw_tokens) < 2:
        return False
    hits = sum(1 for t in kw_tokens if t in clean_resume_tokens)
    return hits > 0 and (hits / len(kw_tokens)) >= 0.5


def match_keywords_and_skills(analyzed_jd: dict, resume_details: dict) -> dict:
    """
    Compare extracted JD keywords & skills against the parsed resume.

    Classifies requirements into:
    - matched_keywords: exact or demonstrated canonical match
    - partially_matched_keywords: synonym/abbreviation match (e.g. 'ML' for 'Machine Learning')
      or partial multi-word phrase overlap
    - related_keywords: closely related technologies found in the resume
    - missing_keywords: required/preferred terms absent or negated/unrelated
    """
    resume_text = resume_details.get("resume_text") or ""
    cand_name = resume_details.get("candidate_name")
    clean_resume_str = preprocess_text(resume_text, strip_pii=True, candidate_name=cand_name)
    clean_resume_tokens = set(clean_resume_str.split())

    res_skill_info = resume_details.get("skill_match_details")
    if not res_skill_info or not (res_skill_info.get("exact") or res_skill_info.get("synonym")):
        res_skill_info = extract_skills_with_match_type(resume_text)

    res_exact_lower = {s.lower(): s for s in res_skill_info.get("exact", [])}
    res_syn_lower = {s.lower(): s for s in res_skill_info.get("synonym", [])}
    res_soft_lower = {s.lower(): s for s in (resume_details.get("soft_skills") or res_skill_info.get("soft_skills", []))}
    res_all_lower = {**res_exact_lower, **res_syn_lower, **res_soft_lower}

    mandatory = analyzed_jd.get("mandatory_keywords") or []
    preferred = analyzed_jd.get("preferred_keywords") or []
    tech_skills = analyzed_jd.get("technical_skills") or []
    soft_skills = analyzed_jd.get("soft_skills") or []
    industry_kws = analyzed_jd.get("industry_keywords") or []

    # Build deduplicated evaluation target list (prioritizing mandatory > tech > preferred > soft > industry)
    ordered_targets = []
    seen_targets = set()
    for group_name, items in (
        ("mandatory", mandatory),
        ("technical", tech_skills),
        ("preferred", preferred),
        ("soft", soft_skills),
        ("industry", industry_kws[:10]),
    ):
        for item in items:
            norm = normalize_skill_name(item)
            key = norm.lower()
            if key and key not in seen_targets:
                seen_targets.add(key)
                ordered_targets.append((norm, group_name))

    matched_keywords = []
    partially_matched_keywords = []
    related_keywords = []
    missing_keywords = []
    match_details = []

    for kw, source_group in ordered_targets:
        kw_low = kw.lower()
        # 1. Exact canonical skill match or exact cleaned phrase match
        if kw_low in res_exact_lower or kw_low in res_soft_lower or _keyword_in_clean_text(kw, clean_resume_tokens, clean_resume_str):
            # Guard: if the skill only appeared in negated/unrelated context and NOT in valid exact/synonym
            if kw_low in {n.lower() for n in res_skill_info.get("negated", [])} and kw_low not in res_all_lower:
                missing_keywords.append(kw)
                match_details.append({"keyword": kw, "category": source_group, "status": "missing", "reason": "Mentioned only in negated or unrelated context"})
                continue
            matched_keywords.append(kw)
            match_details.append({"keyword": kw, "category": source_group, "status": "matched", "reason": "Exact / demonstrated match"})
            continue

        # 2. Synonym / abbreviation match (e.g. ML <-> Machine Learning, sklearn <-> Scikit-learn)
        if kw_low in res_syn_lower:
            partially_matched_keywords.append(kw)
            match_details.append({"keyword": kw, "category": source_group, "status": "partial", "reason": "Matched via synonym/abbreviation (add exact full term for strict ATS parsers)"})
            continue

        # 3. Partial multi-word phrase overlap
        if _partial_phrase_overlap(kw, clean_resume_tokens):
            partially_matched_keywords.append(kw)
            match_details.append({"keyword": kw, "category": source_group, "status": "partial", "reason": "Partial phrase overlap in resume"})
            continue

        # 4. Related technology check
        related_candidates = SKILL_RELATED_MAP.get(kw, [])
        found_related = [r for r in related_candidates if r.lower() in res_all_lower]
        if found_related:
            for rel in found_related:
                if rel not in related_keywords:
                    related_keywords.append(rel)
            missing_keywords.append(kw)
            match_details.append({
                "keyword": kw,
                "category": source_group,
                "status": "missing",
                "related_found": found_related,
                "reason": f"Missing exact skill, though related skill(s) found: {', '.join(found_related)}",
            })
            continue

        # 5. Missing
        missing_keywords.append(kw)
        match_details.append({"keyword": kw, "category": source_group, "status": "missing", "reason": "Not found in resume"})

    # Compute Required Keyword Score (35% weight component)
    req_pool = mandatory if mandatory else tech_skills
    if req_pool:
        req_points = 0.0
        for kw in req_pool:
            kw_low = normalize_skill_name(kw).lower()
            if kw_low in {m.lower() for m in matched_keywords}:
                req_points += 1.0
            elif kw_low in {p.lower() for p in partially_matched_keywords}:
                req_points += 0.75
        required_keyword_score = round((req_points / len(req_pool)) * 100.0, 2)
    else:
        required_keyword_score = None

    # Compute Technical Skill Score (25% weight component)
    if tech_skills:
        tech_points = 0.0
        matched_tech = []
        partial_tech = []
        missing_tech = []
        for sk in tech_skills:
            sk_low = normalize_skill_name(sk).lower()
            if sk_low in {m.lower() for m in matched_keywords}:
                tech_points += 1.0
                matched_tech.append(sk)
            elif sk_low in {p.lower() for p in partially_matched_keywords}:
                tech_points += 0.75
                partial_tech.append(sk)
            else:
                missing_tech.append(sk)
        technical_skill_score = round((tech_points / len(tech_skills)) * 100.0, 2)
    else:
        matched_tech, partial_tech, missing_tech = [], [], []
        technical_skill_score = None

    return {
        "matched_keywords": matched_keywords,
        "partially_matched_keywords": partially_matched_keywords,
        "related_keywords": related_keywords,
        "missing_keywords": missing_keywords,
        "matched_technical_skills": matched_tech,
        "partial_technical_skills": partial_tech,
        "missing_technical_skills": missing_tech,
        "required_keyword_score": required_keyword_score,
        "technical_skill_score": technical_skill_score,
        "match_details": match_details,
    }
