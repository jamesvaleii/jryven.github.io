"""Closed presentation contract shared by the private renderer and the public build."""

import json
import re
from pathlib import Path
from unicodedata import normalize
from urllib.parse import unquote

# Required fields followed by optional fields. Work has its own legacy contract.
SECTIONS = {
    "profiles": ("network url", ""),
    "narratives": ("kind text", ""),
    "volunteer_experience": ("organization position", "start end summary"),
    "education": ("institution", "degree_name degree_type field_of_study start end"),
    "certifications": ("name issuer", "date expires"),
    "skills": ("name category", "since"),
    "expertise": ("name skills", "example"),
    "projects": ("title type description", "format status start end"),
    "achievements": ("topic text", ""),
    "publications": ("name", "publisher release_date summary"),
    "awards": ("title", "awarder date summary"),
    "interests": ("name", ""),
}
OPTIONAL = {"certifications", "projects", "achievements", "publications", "awards", "interests"}
REQUIRED = {"identity", "contact", "work_experience"} | (SECTIONS.keys() - OPTIONAL)
DATES = {"start", "end", "date", "expires", "release_date"}
PROJECT_STATUSES = {"active", "backlog", "complete", "dropped", "reference", "archived"}
KEY_FIELDS = {"profiles": "network", "narratives": "kind", "volunteer_experience": "organization",
              "education": "institution", "projects": "title", "awards": "title"}
RECIPE = Path(__file__).resolve().parent / "contracts/biography/v1/website.json"
PROFILE_URL = {
    "GitHub": re.compile(r"https://(?:www\.)?github\.com/[a-zA-Z0-9-]+/?"),
    "LinkedIn": re.compile(r"https://(?:www\.)?linkedin\.com/in/[a-zA-Z0-9_-]+/?"),
}
EMAIL = re.compile(r"[a-zA-Z0-9_+-]+(?:\.[a-zA-Z0-9_+-]+)*@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+")
# Defense in depth for prose. Explicit fields, reviewed wording and source
# comparisons are still necessary, especially for indirect identifiers.
UNSAFE = re.compile(
    r"[<>@\x00-\x08\x0b-\x1f]|https?://|www\.|(?:mailto|tel):|"
    r"(?:\d[\s./()_\-‐‑‒–—−]*){9}|"
    r"\b\d{1,6}\s+(?:\w+\s+){1,4}(?:street|st|road|rd|avenue|ave|drive|dr|lane|ln|blvd)\b|"
    r"(?:/Users/|/home/|~/|file://)", re.I)


def decode(raw):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate JSON key")
        return dict(pairs)

    return json.loads(raw, object_pairs_hook=unique, parse_constant=int)


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def slugify(label):
    text = normalize("NFKD", label).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def named(pairs):
    """Reject collisions instead of overwriting a record or appending a counter."""
    output = {}
    for slug, value in pairs:
        if (not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug)
                or not re.search("[a-z]", slug) or slug in output):
            raise ValueError("Expected a unique descriptive slug")
        output[slug] = value
    return output


def skill_key(label):
    # Keep implementation details in the display name (e.g. Shopify APIs).
    return slugify(label.split(" (", 1)[0])


def display(doc, iso_date):
    """Give the biography readable keys without changing either work adapter."""
    def dated(row):
        return {k: iso_date(v) if k in DATES and v is not None else v for k, v in row.items()}

    def records(section, rows):
        for row in rows:
            if section == "contact":
                yield row["kind"], row["value"]
            elif section == "work_experience":
                yield row["entry_id"], dated({k: row[k] for k in
                                              ("company", "job_title", "start", "end", "summary")})
            elif section == "narratives":
                yield slugify(row["kind"]), row["text"]
            elif section == "skills":
                yield skill_key(row["name"]), row
            elif section == "expertise":
                links = named((skill_key(name), name) for name in row["skills"])
                yield slugify(row["name"]), {**row, "skills": links}
            else:
                yield slugify(row[KEY_FIELDS.get(section, "name")]), dated(row)

    result = {"identity": doc["identity"]}
    for section, rows in doc.items():
        if section not in ("identity", "achievements"):
            result[section] = named(records(section, rows))
    highlights = [(job["entry_id"] + "-" + topic, {"company": job["company"], "text": text})
                  for job in doc["work_experience"] for topic, text in job["highlights"].items()]
    highlights.extend((row["topic"], {"text": row["text"]}) for row in doc.get("achievements", []))
    if highlights:
        result["achievements"] = named(highlights)
    return result


def plain_text(value, forbidden=()):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty string")
    text = normalize("NFKC", unquote(value)).casefold()
    digits = re.sub(r"\D", "", text)
    if UNSAFE.search(text) or any(
            (token.isdecimal() and len(token) >= 7 and token in digits)
            or re.search(r"(?<!\w)" + re.escape(token) + r"(?!\w)", text) for token in forbidden):
        raise ValueError("Possible personal information or unsafe text in presentation")


def check_range(start, end):
    """Compare ISO dates only to the precision known for both."""
    shared = min(len(start), len(end))
    if end[:shared] < start[:shared]:
        raise ValueError("End precedes start")


def check(doc, date_check, forbidden=()):
    if not isinstance(doc, dict) or not REQUIRED <= doc.keys() <= REQUIRED | OPTIONAL:
        raise ValueError("Unexpected or missing presentation sections")
    identity = doc["identity"]
    if not isinstance(identity, dict) or identity.keys() - {"title"}:
        raise ValueError("Identity may only expose a professional title")
    contacts = doc["contact"]
    if not isinstance(contacts, list) or len(contacts) > 1:
        raise ValueError("At most one email is permitted")
    for entry in contacts:
        if (not isinstance(entry, dict) or set(entry) != {"kind", "value"} or entry["kind"] != "email"
                or not isinstance(entry["value"], str) or not EMAIL.fullmatch(entry["value"])):
            raise ValueError("Expected a single email address")
        plain_text(entry["value"].replace("@", " "))
    if "title" in identity:
        plain_text(identity["title"], forbidden)
    policy = decode(RECIPE.read_bytes())
    linked_skills = set()
    for key, (required, optional) in SECTIONS.items():
        if key not in doc:
            continue
        rows = doc[key]
        if not isinstance(rows, list) or (key in OPTIONAL and not rows):
            raise ValueError("Invalid or empty presentation collection")
        fields = set(required.split())
        for row in rows:
            if not isinstance(row, dict) or not fields <= row.keys() <= fields | set(optional.split()):
                raise ValueError("Invalid presentation fields")
            if ((key == "profiles" and row["network"] not in policy[key])
                    or (key == "narratives" and row["kind"] not in policy[key])):
                raise ValueError("Unexpected profile network or narrative kind")
            if key == "projects":
                if row["type"] != "project" or ("status" in row and row["status"] not in PROJECT_STATUSES):
                    raise ValueError("Expected a portfolio project and a known Voyante status")
                if "format" in row and row["format"] not in ("application", "case_study"):
                    raise ValueError("Unexpected project format")
            dates = {}
            for name, value in row.items():
                if key == "profiles" and name == "url":
                    pattern = PROFILE_URL.get(row["network"])
                    if not pattern or not isinstance(value, str) or not pattern.fullmatch(value):
                        raise ValueError("Expected a canonical HTTPS profile URL")
                    plain_text(value.rstrip("/").rsplit("/", 1)[-1])
                elif key == "skills" and name == "since":
                    if not isinstance(value, str) or not re.fullmatch(r"[12][0-9]{3}", value):
                        raise ValueError("Expected a four-digit year")
                elif key == "expertise" and name == "skills":
                    if not isinstance(value, list) or not value:
                        raise ValueError("Expected a nonempty list of display names")
                    for label in value:
                        plain_text(label, forbidden)
                    linked_skills.update(value)
                elif name in DATES:
                    dates[name] = date_check(value)
                else:
                    plain_text(value, forbidden)
            for start, end in (("start", "end"), ("date", "expires")):
                if start in dates and end in dates:
                    check_range(dates[start], dates[end])
    if not linked_skills <= {item["name"] for item in doc["skills"]}:
        raise ValueError("Link to an undisplayed skill")
    # Work dates and keys are checked by resume_view before this pass.
    for job in doc["work_experience"]:
        for value in (job["entry_id"], job["company"], job["job_title"], job["summary"],
                      *job["highlights"], *job["highlights"].values()):
            plain_text(value, forbidden)
