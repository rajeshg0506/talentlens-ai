"""Job description analyzer grouping extracted requirements, skills, verbs, and industry keywords."""
import re

from services.keyword_extractor import extract_action_verbs, extract_keywords_nlp
from services.resume_parser import DEGREE_LEVELS
from services.skill_extractor import (
    extract_skills,
    extract_soft_skills,
    extract_tools,
    parse_skill_list,
)

_MANDATORY_CUES = re.compile(
    r"\b(?:required|must have|mandatory|essential|minimum|need to have|core skills?|qualifications?)\b",
    re.IGNORECASE,
)
_PREFERRED_CUES = re.compile(
    r"\b(?:preferred|nice to have|good to have|bonus|plus|desired|optional|advantageous)\b",
    re.IGNORECASE,
)
_RESPONSIBILITY_CUES = re.compile(
    r"\b(?:responsibilities|what you will do|key duties|day-to-day|you will|role overview)\b",
    re.IGNORECASE,
)


def _split_jd_sections(jd_text: str) -> dict[str, list[str]]:
    """Classify JD lines/clauses into mandatory, preferred, responsibility, and general buckets."""
    buckets = {"mandatory": [], "preferred": [], "responsibilities": [], "general": []}
    current = "general"

    for raw_line in (jd_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _PREFERRED_CUES.search(line) and len(line) < 90:
            current = "preferred"
        elif _MANDATORY_CUES.search(line) and len(line) < 90:
            current = "mandatory"
        elif _RESPONSIBILITY_CUES.search(line) and len(line) < 90:
            current = "responsibilities"

        # Inline cue overrides line bucket
        if _PREFERRED_CUES.search(line):
            buckets["preferred"].append(line)
        elif _MANDATORY_CUES.search(line):
            buckets["mandatory"].append(line)
        else:
            buckets[current].append(line)

    return buckets


def _extract_jd_experience(jd_text: str) -> dict:
    """Extract required experience years and summary phrases from job description."""
    if not jd_text:
        return {"min_years": None, "max_years": None, "summary": None, "phrases": []}

    range_m = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:-|to|–)\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience)?",
        jd_text,
        flags=re.IGNORECASE,
    )
    if range_m:
        min_y = float(range_m.group(1))
        max_y = float(range_m.group(2))
        return {
            "min_years": min_y,
            "max_years": max_y,
            "summary": f"{min_y:g}-{max_y:g} years",
            "phrases": [range_m.group(0).strip()],
        }

    single_matches = re.findall(
        r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:relevant\s+|industry\s+|professional\s+)?experience",
        jd_text,
        flags=re.IGNORECASE,
    )
    if not single_matches:
        single_matches = re.findall(
            r"(?:minimum|min\.?|at least)\s+(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
            jd_text,
            flags=re.IGNORECASE,
        )
    if single_matches:
        min_y = float(single_matches[0])
        return {
            "min_years": min_y,
            "max_years": None,
            "summary": f"{min_y:g}+ years",
            "phrases": [f"{min_y:g}+ years experience"],
        }

    if re.search(r"\b(?:entry[\s\-]level|fresher|junior|0\s+years)\b", jd_text, re.IGNORECASE):
        return {"min_years": 0.0, "max_years": None, "summary": "Entry-level / 0+ years", "phrases": ["Entry-level"]}

    return {"min_years": None, "max_years": None, "summary": None, "phrases": []}


def _extract_jd_education(jd_text: str) -> dict:
    """Extract required educational qualifications from job description."""
    if not jd_text:
        return {"level": None, "level_name": None, "keywords": []}

    matched_levels = []
    for rank, label, patterns in DEGREE_LEVELS:
        if any(re.search(pat, jd_text, re.IGNORECASE) for pat in patterns):
            matched_levels.append((rank, label))

    field_matches = re.findall(
        r"\b(?:computer science|information technology|software engineering|data science|engineering|mathematics|statistics|related technical field)\b",
        jd_text,
        flags=re.IGNORECASE,
    )
    keywords = []
    seen = set()
    for _, label in matched_levels:
        if label.lower() not in seen:
            seen.add(label.lower())
            keywords.append(label)
    for f in field_matches:
        ft = f.strip().title()
        if ft.lower() not in seen:
            seen.add(ft.lower())
            keywords.append(ft)

    if not matched_levels:
        return {"level": None, "level_name": None, "keywords": keywords}

    # Pick lowest qualifying required tier if "Bachelor's or Master's" is mentioned
    lowest_rank, lowest_label = min(matched_levels, key=lambda x: x[0])
    return {"level": lowest_rank, "level_name": lowest_label, "keywords": keywords}


def analyze_job_description(
    job_description: str,
    job_title: str = "",
    company_name: str = "",
) -> dict:
    """
    Analyze a complete job description and group extracted keywords into:
    1. mandatory_keywords
    2. preferred_keywords
    3. technical_skills
    4. soft_skills
    5. education
    6. experience
    7. responsibilities
    Plus tools_and_technologies, action_verbs, and industry_keywords.
    """
    combined = "\n".join(filter(None, [job_title, job_description]))
    buckets = _split_jd_sections(job_description)

    all_tech = extract_skills(combined)
    soft_skills = extract_soft_skills(combined)
    tools = extract_tools(combined)
    action_verbs = extract_action_verbs(combined)
    industry_keywords = extract_keywords_nlp(combined, top_n=18)

    pref_text = "\n".join(buckets["preferred"])
    preferred_skills = extract_skills(pref_text)
    pref_lower = {s.lower() for s in preferred_skills}

    mandatory_text = "\n".join(buckets["mandatory"] + buckets["general"] + [job_title])
    mandatory_skills = extract_skills(mandatory_text)
    # Any technical skill not exclusively inside preferred cues defaults to mandatory
    if not mandatory_skills:
        mandatory_skills = [s for s in all_tech if s.lower() not in pref_lower]

    mandatory_keywords = list(dict.fromkeys(mandatory_skills))
    preferred_keywords = [s for s in preferred_skills if s.lower() not in {m.lower() for m in mandatory_keywords}]

    # Extract concise responsibility statements
    responsibilities = []
    resp_pool = buckets["responsibilities"] or [
        ln for ln in (job_description or "").splitlines()
        if ln.strip().startswith(("-", "•", "*")) or any(v in ln.lower() for v in ("build", "design", "develop", "manage", "collaborate", "implement", "deploy"))
    ]
    for line in resp_pool:
        clean_line = line.lstrip("-•*0123456789.) ").strip()
        if 12 <= len(clean_line) <= 220 and clean_line not in responsibilities:
            responsibilities.append(clean_line)
        if len(responsibilities) >= 8:
            break

    edu_info = _extract_jd_education(combined)
    exp_info = _extract_jd_experience(combined)

    return {
        "job_title": (job_title or "").strip(),
        "company_name": (company_name or "").strip(),
        "job_description": (job_description or "").strip(),
        "mandatory_keywords": mandatory_keywords,
        "preferred_keywords": preferred_keywords,
        "technical_skills": all_tech,
        "soft_skills": soft_skills,
        "tools_and_technologies": tools,
        "education": edu_info,
        "experience": exp_info,
        "responsibilities": responsibilities,
        "action_verbs": action_verbs,
        "industry_keywords": industry_keywords,
    }


def apply_user_keyword_edits(analyzed_jd: dict, form_data: dict) -> dict:
    """Apply recruiter/applicant edits to extracted keyword groups before resume comparison."""
    updated = dict(analyzed_jd)
    updated["mandatory_keywords"] = parse_skill_list(form_data.get("mandatory_keywords", ""))
    updated["preferred_keywords"] = parse_skill_list(form_data.get("preferred_keywords", ""))
    updated["technical_skills"] = parse_skill_list(form_data.get("technical_skills", ""))
    updated["soft_skills"] = parse_skill_list(form_data.get("soft_skills", ""))
    updated["tools_and_technologies"] = parse_skill_list(form_data.get("tools_and_technologies", ""))
    updated["industry_keywords"] = parse_skill_list(form_data.get("industry_keywords", ""))

    # Ensure technical_skills stays superset of mandatory + preferred technical entries if edited
    req_edu_text = (form_data.get("required_education") or "").strip()
    if req_edu_text:
        edu_parsed = _extract_jd_education(req_edu_text)
        if not edu_parsed["keywords"]:
            edu_parsed["keywords"] = [req_edu_text]
        updated["education"] = edu_parsed
    elif "required_education" in form_data:
        updated["education"] = {"level": None, "level_name": None, "keywords": []}

    raw_min_exp = (form_data.get("min_experience") or "").strip()
    if raw_min_exp:
        try:
            min_y = float(raw_min_exp)
            updated["experience"] = {
                "min_years": min_y,
                "max_years": updated.get("experience", {}).get("max_years"),
                "summary": f"{min_y:g}+ years",
                "phrases": [f"{min_y:g}+ years experience"],
            }
        except ValueError:
            pass
    elif "min_experience" in form_data:
        updated["experience"] = {"min_years": None, "max_years": None, "summary": None, "phrases": []}

    raw_resp = (form_data.get("responsibilities") or "").strip()
    if raw_resp:
        updated["responsibilities"] = [r.strip("-•* ").strip() for r in raw_resp.splitlines() if r.strip()]

    return updated
