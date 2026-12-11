"""Resume file validation, text extraction (PDF/DOCX), and structured NLP/regex extraction."""
import datetime
import hashlib
import io
import os
import re
import uuid
import zipfile

import docx
import pymupdf
from werkzeug.utils import secure_filename

from services.skill_extractor import extract_skills, extract_skills_with_match_type
from services.text_preprocessor import split_sections_with_headings

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
PHONE_REGEX = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.\-]?)?(?:"
    r"\(\d{3,5}\)[\s.\-]?\d{3,5}[\s.\-]?\d{4}"
    r"|\d{3,5}[\s.\-]\d{3,5}[\s.\-]\d{3,5}"
    r"|\d{5}[\s.\-]\d{5}"
    r"|\d{10,13}"
    r")(?!\d)"
)

SECTION_HEADERS = {
    "summary", "objective", "profile", "about me", "career objective",
    "experience", "work experience", "professional experience", "employment",
    "employment history", "work history", "education", "academic background",
    "educational qualifications", "qualifications", "skills", "technical skills",
    "core competencies", "projects", "key projects", "academic projects",
    "personal projects", "certifications", "certificates", "licenses",
    "achievements", "awards", "publications", "languages", "interests",
    "references", "declaration", "resume", "curriculum vitae", "cv",
}

DEGREE_LEVELS = [
    (4, "PhD / Doctorate", [r"\bph\.?\s?d\b", r"\bdoctorate\b", r"\bdoctor of philosophy\b"]),
    (3, "Master's", [
        r"\bm\.?\s?tech\b", r"\bm\.?\s?e\.?\b", r"\bm\.?\s?s\.?\b", r"\bm\.?\s?sc\b",
        r"\bmba\b", r"\bmca\b", r"\bmaster(?:'s|s)?\b", r"\bpost\s?graduate\b",
    ]),
    (2, "Bachelor's", [
        r"\bb\.?\s?tech\b", r"\bb\.?\s?e\.?\b", r"\bb\.?\s?s\.?\b", r"\bb\.?\s?sc\b",
        r"\bbca\b", r"\bb\.?\s?com\b", r"\bb\.?\s?a\.?\b", r"\bbachelor(?:'s|s)?\b",
        r"\bundergraduate\b",
    ]),
    (1, "Diploma / Associate", [r"\bdiploma\b", r"\bassociate(?:'s|s)?\s+degree\b", r"\bpolytechnic\b"]),
    (0, "High School", [r"\bhigh school\b", r"\b12th\b", r"\bhsc\b", r"\bssc\b", r"\bsecondary\b"]),
]

MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def allowed_extension(filename: str) -> str | None:
    """Return lowercase extension if allowed ('pdf' or 'docx'), else None."""
    if not filename or "." not in filename:
        return None
    ext = filename.rsplit(".", 1)[1].lower().strip()
    return ext if ext in {"pdf", "docx"} else None


def validate_file_content(file_bytes: bytes, ext: str) -> tuple[bool, str]:
    """
    Validate actual file content (magic bytes & structural parsing) to prevent
    spoofed extensions or corrupted/empty files.
    """
    if not file_bytes:
        return False, "Uploaded file is empty."

    if ext == "pdf":
        header = file_bytes[:1024].lstrip()
        if not header.startswith(b"%PDF-"):
            return False, "File content does not match a valid PDF header."
        try:
            with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
                if doc.page_count == 0:
                    return False, "PDF contains zero pages."
        except Exception:
            return False, "Unable to open PDF; file appears corrupted."
        return True, ""

    if ext == "docx":
        if not file_bytes.startswith(b"PK"):
            return False, "File content does not match a valid DOCX archive."
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                if "word/document.xml" not in zf.namelist():
                    return False, "Invalid DOCX structure (missing word/document.xml)."
            docx.Document(io.BytesIO(file_bytes))
        except Exception:
            return False, "Unable to parse DOCX; file appears corrupted."
        return True, ""

    return False, "Unsupported file format. Only PDF and DOCX are allowed."


def compute_file_hash(file_bytes: bytes) -> str:
    """Return SHA-256 hex digest for duplicate detection."""
    return hashlib.sha256(file_bytes).hexdigest()


def save_validated_resume(file_storage, upload_folder: str, max_bytes: int) -> dict:
    """
    Validate, hash, and securely save an uploaded resume FileStorage object.
    Returns dict with ok, error, stored_filename, original_filename, filepath, file_hash, ext, bytes.
    """
    original_filename = secure_filename(file_storage.filename or "")
    ext = allowed_extension(original_filename)
    if not ext:
        return {
            "ok": False,
            "original_filename": file_storage.filename or "unknown",
            "error": "Invalid file extension. Only PDF and DOCX files are supported.",
        }

    file_bytes = file_storage.read()
    if len(file_bytes) > max_bytes:
        mb = max_bytes / (1024 * 1024)
        return {
            "ok": False,
            "original_filename": original_filename,
            "error": f"File exceeds maximum allowed size of {mb:.1f} MB.",
        }

    is_valid, err_msg = validate_file_content(file_bytes, ext)
    if not is_valid:
        return {
            "ok": False,
            "original_filename": original_filename,
            "error": err_msg,
        }

    os.makedirs(upload_folder, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    filepath = os.path.join(upload_folder, unique_name)
    with open(filepath, "wb") as f:
        f.write(file_bytes)

    return {
        "ok": True,
        "original_filename": original_filename,
        "stored_filename": unique_name,
        "filepath": filepath,
        "file_hash": compute_file_hash(file_bytes),
        "ext": ext,
        "bytes": file_bytes,
    }


def extract_text_from_pdf(source) -> str:
    """Extract plain text from a PDF file path or raw bytes using PyMuPDF."""
    text_parts = []
    if isinstance(source, (bytes, bytearray)):
        doc = pymupdf.open(stream=source, filetype="pdf")
    else:
        doc = pymupdf.open(source)
    try:
        for page in doc:
            page_text = page.get_text("text")
            if page_text:
                text_parts.append(page_text)
    finally:
        doc.close()
    return "\n".join(text_parts).strip()


def extract_text_from_docx(source) -> str:
    """Extract text from paragraphs and tables of a DOCX file path or raw bytes."""
    if isinstance(source, (bytes, bytearray)):
        document = docx.Document(io.BytesIO(source))
    else:
        document = docx.Document(source)

    lines = []
    for para in document.paragraphs:
        if para.text and para.text.strip():
            lines.append(para.text.strip())

    for table in document.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if row_cells:
                lines.append(" | ".join(dict.fromkeys(row_cells)))

    return "\n".join(lines).strip()


def extract_resume_text(filepath: str = None, file_bytes: bytes = None, ext: str = None) -> str:
    """Dispatch text extraction by file extension."""
    if ext is None and filepath:
        ext = allowed_extension(filepath)
    source = file_bytes if file_bytes is not None else filepath
    if source is None:
        return ""
    if ext == "pdf":
        return extract_text_from_pdf(source)
    if ext == "docx":
        return extract_text_from_docx(source)
    raise ValueError(f"Unsupported extension for extraction: {ext}")


def extract_email(text: str) -> str | None:
    """Extract first valid email address from resume text, or None."""
    if not text:
        return None
    match = EMAIL_REGEX.search(text)
    return match.group(0).strip() if match else None


def extract_phone(text: str) -> str | None:
    """Extract first plausible phone number (10-15 digits) from resume text, or None."""
    if not text:
        return None
    for match in PHONE_REGEX.finditer(text):
        candidate = match.group(0).strip()
        digits = re.sub(r"\D", "", candidate)
        # Filter out year ranges like 2020-2024 (8 digits) and overly short/long numbers
        if 10 <= len(digits) <= 15:
            return candidate
    return None


def extract_candidate_name(text: str) -> str | None:
    """
    Heuristically extract candidate name from top lines of the resume.
    Returns None if no plausible name is present (never invents a name).
    """
    if not text:
        return None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines[:8]:
        # Clean common prefixes like "Name: John Doe"
        cleaned = re.sub(r"^(?:name|candidate\s*name)\s*[:\-]\s*", "", line, flags=re.IGNORECASE).strip()
        if not cleaned or len(cleaned) > 60:
            continue
        lowered = cleaned.lower().strip(":- ")
        if lowered in SECTION_HEADERS:
            continue
        if EMAIL_REGEX.search(cleaned) or "http" in lowered or "linkedin" in lowered or "github" in lowered:
            continue
        if re.search(r"\d", cleaned):
            continue
        # Remove pipe/bullet tails if contact info is on same line
        first_chunk = re.split(r"[|•·]", cleaned)[0].strip()
        words = first_chunk.split()
        if 2 <= len(words) <= 4 and all(re.match(r"^[A-Za-z][A-Za-z.'\-]*$", w) for w in words):
            # Avoid matching job titles like "Senior Software Engineer"
            title_words = {"engineer", "developer", "analyst", "scientist", "manager", "intern", "architect", "consultant", "specialist", "lead", "senior", "junior"}
            if any(w.lower() in title_words for w in words):
                continue
            return " ".join(w.capitalize() if w.isupper() else w for w in words)
    return None


def _split_sections(text: str) -> dict[str, list[str]]:
    """Split resume text into logical sections based on recognized headings."""
    sections: dict[str, list[str]] = {"_header": []}
    current = "_header"
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        normalized = re.sub(r"[:\-–—_]+$", "", line).strip().lower()
        if len(normalized) <= 40 and normalized in SECTION_HEADERS:
            if any(k in normalized for k in ("experience", "employment", "work")):
                current = "experience"
            elif "education" in normalized or "qualification" in normalized or "academic" in normalized:
                current = "education"
            elif "skill" in normalized or "competenc" in normalized:
                current = "skills"
            elif "project" in normalized:
                current = "projects"
            elif "certif" in normalized or "license" in normalized:
                current = "certifications"
            else:
                current = normalized
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def extract_education(text: str, sections: dict[str, list[str]] = None) -> dict:
    """
    Extract educational qualifications and highest degree level.
    Returns {'level': int|None, 'level_name': str|None, 'entries': list[str], 'summary': str|None}.
    """
    if not text:
        return {"level": None, "level_name": None, "entries": [], "summary": None}
    sections = sections or _split_sections(text)
    edu_lines = sections.get("education", [])
    search_pool = "\n".join(edu_lines) if edu_lines else text

    best_level = None
    best_name = None
    for level_rank, level_label, patterns in DEGREE_LEVELS:
        if any(re.search(pat, search_pool, re.IGNORECASE) for pat in patterns):
            best_level = level_rank
            best_name = level_label
            break

    entries = []
    if edu_lines:
        for line in edu_lines[:6]:
            if len(line) >= 4:
                entries.append(line)
    elif best_name:
        for line in text.splitlines():
            s = line.strip()
            if s and any(
                re.search(pat, s, re.IGNORECASE)
                for _, _, pats in DEGREE_LEVELS
                for pat in pats
            ):
                entries.append(s)
                if len(entries) >= 3:
                    break

    summary = " | ".join(entries) if entries else best_name
    return {
        "level": best_level,
        "level_name": best_name,
        "entries": entries,
        "summary": summary,
    }


def _parse_year_month(token: str, default_month: int = 1) -> int | None:
    """Convert a date token like 'Jan 2020', '06/2021', '2022', or 'Present' to total months."""
    t = token.strip().lower()
    if t in {"present", "current", "now", "till date", "ongoing"}:
        now = datetime.date.today()
        return now.year * 12 + now.month

    m_name_yr = re.match(r"([a-z]+)\.?\s*[-/]?\s*(\d{4})", t)
    if m_name_yr and m_name_yr.group(1) in MONTH_MAP:
        return int(m_name_yr.group(2)) * 12 + MONTH_MAP[m_name_yr.group(1)]

    m_num_yr = re.match(r"(\d{1,2})\s*[-/]\s*(\d{4})", t)
    if m_num_yr:
        month = max(1, min(12, int(m_num_yr.group(1))))
        return int(m_num_yr.group(2)) * 12 + month

    m_yr = re.match(r"^((?:19|20)\d{2})$", t)
    if m_yr:
        return int(m_yr.group(1)) * 12 + default_month
    return None


def extract_experience_years(text: str, sections: dict[str, list[str]] = None) -> float | None:
    """
    Extract total years of work experience from explicit mentions or employment date ranges.
    Returns float (e.g. 3.5) or None if experience cannot be determined.
    """
    if not text:
        return None
    sections = sections or _split_sections(text)

    # 1. Explicit years of experience statements
    explicit_matches = re.findall(
        r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:work\s+|industry\s+|professional\s+)?experience",
        text,
        flags=re.IGNORECASE,
    )
    if not explicit_matches:
        explicit_matches = re.findall(
            r"experience\s*[:\-]\s*(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
            text,
            flags=re.IGNORECASE,
        )
    if explicit_matches:
        values = [float(v) for v in explicit_matches if 0.0 <= float(v) <= 50.0]
        if values:
            return round(max(values), 1)

    if re.search(r"\b(?:fresher|entry[\s\-]level|no prior experience|0\s+years)\b", text, re.IGNORECASE):
        return 0.0

    # 2. Compute merged intervals from work experience section date ranges
    exp_lines = sections.get("experience", [])
    exp_text = "\n".join(exp_lines) if exp_lines else ""
    if not exp_text:
        return None

    date_token = r"(?:(?:[a-zA-Z]{3,9}\.?\s+)?(?:19|20)\d{2}|\d{1,2}/(?:19|20)\d{2}|present|current|now|till date|ongoing)"
    range_pattern = re.compile(rf"({date_token})\s*(?:-|–|—|to)\s*({date_token})", re.IGNORECASE)

    intervals = []
    for start_str, end_str in range_pattern.findall(exp_text):
        start_m = _parse_year_month(start_str, default_month=1)
        end_m = _parse_year_month(end_str, default_month=12)
        if start_m and end_m and end_m >= start_m:
            intervals.append((start_m, end_m))

    if not intervals:
        return None

    # Merge overlapping intervals so concurrent jobs are not double-counted
    intervals.sort()
    merged = [intervals[0]]
    for start_m, end_m in intervals[1:]:
        prev_start, prev_end = merged[-1]
        if start_m <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end_m))
        else:
            merged.append((start_m, end_m))

    total_months = sum((end_m - start_m + 1) for start_m, end_m in merged)
    return round(total_months / 12.0, 1)


def extract_previous_companies(text: str, sections: dict[str, list[str]] = None) -> list[str]:
    """Extract likely company/organization names from the experience section."""
    if not text:
        return []
    sections = sections or _split_sections(text)
    exp_lines = sections.get("experience", [])
    if not exp_lines:
        return []

    companies = []
    seen = set()
    corp_suffix = re.compile(
        r"\b(inc\.?|ltd\.?|llc|corp\.?|corporation|technologies|solutions|systems|labs|pvt|private limited|software|consulting|studio|group)\b",
        re.IGNORECASE,
    )
    at_pattern = re.compile(r"\b(?:at|@)\s+([A-Z][A-Za-z0-9&.,\-\s]{2,40})")

    for line in exp_lines:
        if line.startswith(("-", "•", "*")) and len(line.split()) > 8:
            continue
        m_at = at_pattern.search(line)
        if m_at:
            comp = re.split(r"[|,(]|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|\d{4})\b", m_at.group(1), flags=re.IGNORECASE)[0].strip(" -–|,")
            if 2 <= len(comp) <= 50 and comp.lower() not in seen:
                seen.add(comp.lower())
                companies.append(comp)
                continue

        if corp_suffix.search(line):
            parts = re.split(r"[|–—]|\s+-\s+", line)
            for part in parts:
                p = part.strip(" ,|•-")
                if corp_suffix.search(p) and 3 <= len(p) <= 60 and p.lower() not in seen:
                    seen.add(p.lower())
                    companies.append(p)
                    break

    return companies[:8]


def extract_section_items(sections: dict[str, list[str]], key: str, max_items: int = 8) -> list[str]:
    """Extract clean items from a named section (certifications or projects)."""
    lines = sections.get(key, [])
    items = []
    for line in lines:
        cleaned = line.lstrip("-•*0123456789.) ").strip()
        if len(cleaned) >= 4:
            items.append(cleaned)
        if len(items) >= max_items:
            break
    return items


def inspect_document_structure(file_bytes: bytes, ext: str) -> dict:
    """Inspect physical layout signals (pages, images, tables) for ATS formatting checks."""
    meta = {"ext": ext, "page_count": 1, "image_count": 0, "table_count": 0}
    if not file_bytes:
        return meta
    try:
        if ext == "pdf":
            with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
                meta["page_count"] = doc.page_count
                img_count = 0
                tbl_count = 0
                for page in doc:
                    img_count += len(page.get_images(full=True))
                    try:
                        tables = page.find_tables()
                        tbl_count += len(tables.tables) if tables else 0
                    except Exception:
                        pass
                meta["image_count"] = img_count
                meta["table_count"] = tbl_count
        elif ext == "docx":
            document = docx.Document(io.BytesIO(file_bytes))
            meta["table_count"] = len(document.tables)
            meta["image_count"] = len(document.inline_shapes)
            meta["paragraph_count"] = len(document.paragraphs)
    except Exception:
        pass
    return meta


def extract_resume_details(raw_text: str, format_metadata: dict = None) -> dict:
    """
    Extract all structured candidate fields from resume text.
    Missing fields are returned as None or [] rather than invented.
    """
    text = (raw_text or "").strip()
    if not text:
        return {
            "candidate_name": None,
            "email": None,
            "phone": None,
            "technical_skills": [],
            "soft_skills": [],
            "technical_tools": [],
            "skill_match_details": {"exact": [], "synonym": [], "negated": []},
            "summary_text": None,
            "education": None,
            "education_level": None,
            "education_level_name": None,
            "experience_years": None,
            "experience_entries": [],
            "previous_companies": [],
            "certifications": [],
            "projects": [],
            "sections": {},
            "raw_headings": [],
            "format_metadata": format_metadata or {},
            "resume_text": "",
        }

    parsed_struct = split_sections_with_headings(text)
    sections = parsed_struct["sections"]
    edu_info = extract_education(text, sections=sections)
    skill_info = extract_skills_with_match_type(text)
    summary_lines = sections.get("summary", [])
    exp_lines = sections.get("experience", [])

    return {
        "candidate_name": extract_candidate_name(text),
        "email": extract_email(text),
        "phone": extract_phone(text),
        "technical_skills": skill_info["exact"] + skill_info["synonym"],
        "soft_skills": skill_info["soft_skills"],
        "technical_tools": skill_info["tools"],
        "skill_match_details": {
            "exact": skill_info["exact"],
            "synonym": skill_info["synonym"],
            "negated": skill_info["negated"],
        },
        "summary_text": " ".join(summary_lines).strip() if summary_lines else None,
        "education": edu_info["summary"],
        "education_level": edu_info["level"],
        "education_level_name": edu_info["level_name"],
        "experience_years": extract_experience_years(text, sections=sections),
        "experience_entries": exp_lines[:15],
        "previous_companies": extract_previous_companies(text, sections=sections),
        "certifications": extract_section_items(sections, "certifications"),
        "projects": extract_section_items(sections, "projects"),
        "sections": sections,
        "raw_headings": parsed_struct["raw_headings"],
        "format_metadata": format_metadata or {},
        "resume_text": text,
    }
