"""Reference validation and read-only projections for the biography/v1 draft."""

import json
import os
import stat
from copy import deepcopy
from datetime import date
from graphlib import TopologicalSorter
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


SCHEMA = json.loads(Path(__file__).with_name("biography.schema.json").read_text(encoding="utf-8"))
OPERATOR_BIO = Path.home() / ".config/platform/operator/bio.json"
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
ELIGIBLE = {"verified", "operator_verified", "verified_qualitative"}
LINKS = {"skill_ids": "skills", "work_ids": "work_experience",
         "achievement_ids": "achievements", "claim_ids": "claims", "extends": "claims"}
WORK_SCHEMA = "application-helper.data.work-experience/v1"


def iso(value):
    """Validate actual calendar days without adding precision to the output."""
    parts = [value[k] for k in ("year", "month", "day") if k in value]
    if any(type(part) is not int for part in parts):
        raise ValueError("Date components must be integers")
    date(*(parts + [1] * (3 - len(parts))))
    return "-".join(f"{part:02}" for part in parts)


def validate(doc):
    """Apply JSON Schema, then enforce constraints across records."""
    VALIDATOR.validate(doc)
    records = {"identity": [doc["identity"]]}
    records.update((k, v) for k, v in doc.items() if isinstance(v, list))
    kinds = {}
    for kind, items in records.items():
        for item in items:
            if item["id"] in kinds:
                raise ValueError("Duplicate record id")
            kinds[item["id"]] = kind

    urls = set()
    for profile in doc.get("profiles", []):
        for url in (profile["url"], *profile.get("aliases", [])):
            if url in urls:
                raise ValueError("Duplicate profile URL or alias")
            urls.add(url)

    claims = {c["id"]: c for c in doc.get("claims", [])}
    parents = {k: c.get("extends", []) for k, c in claims.items()}
    eligible = set()
    for key in TopologicalSorter(parents).static_order():
        if key not in claims:
            raise ValueError("Unknown parent claim")
        claim = claims[key]
        if (claim["authority"] == "candidate_fact" and claim["verification_status"] in ELIGIBLE
                and eligible.issuperset(parents[key])):
            eligible.add(key)
    slugs, primary = set(), set()
    for items in records.values():
        for item in items:
            for ref in item.get("source_refs", []):
                if kinds.get(ref["source_id"]) != "sources":
                    raise ValueError("Unknown source")
                if not set(ref.get("fields", [])) <= item.keys():
                    raise ValueError("Provenance refers to an absent field")
            for key, kind in LINKS.items():
                if any(kinds.get(i) != kind for i in item.get(key, [])):
                    raise ValueError(f"Invalid reference in {key}")
            if item.get("review") == "approved" and not eligible.issuperset(item.get("claim_ids", [])):
                raise ValueError("Approval requires eligible factual evidence")
            for value in item.values():
                if isinstance(value, dict) and "precision" in value:
                    iso(value)
            for left, right in (("start", "end"), ("date", "expires")):
                if item.get(left) and item.get(right):
                    start, end = iso(item[left]), iso(item[right])
                    n = min(len(start), len(end))
                    if end[:n] < start[:n]:
                        raise ValueError("Reversed date range")
            if "public_slug" in item:
                if item["public_slug"] in kinds:
                    raise ValueError("Public slug must be independent of private IDs")
                if item["public_slug"] in slugs:
                    raise ValueError("Duplicate public slug")
                slugs.add(item["public_slug"])
            if item.get("primary") and item["review"] == "approved":
                if item["kind"] in primary:
                    raise ValueError("Ambiguous primary contact")
                primary.add(item["kind"])


def select(row, *fields):
    return {key: deepcopy(row[key]) for key in fields if key in row}


def work_fields(job):
    """Fields common to the website and both work section adapters."""
    return select(job, "company", "job_title", "start", "end", "summary")


def private_bytes(path):
    """Accept an owner-only file or the read-only Linux platform installation."""
    info = path.lstat()
    mode = stat.S_IMODE(info.st_mode)
    owned = info.st_uid == os.getuid() and mode in {0o400, 0o600}
    protected = info.st_uid == 0 and info.st_gid == os.getgid() and mode == 0o440
    if (path.resolve() != path or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or not (owned or protected)):
        raise ValueError("Expected a protected private file")
    return path.read_bytes()


def cover_letter_phone(path=OPERATOR_BIO):
    """Private template input. Do not print it, log it or cache it with web output."""
    try:
        person = json.loads(private_bytes(path))
        validate(person)
        phones = [row["value"] for row in person.get("contact", [])
                  if row["kind"] == "phone" and row.get("primary") is True
                  and row["review"] == "approved" and row["visibility"] == "private"]
        if len(phones) == 1 and phones[0].strip():
            return phones[0]
    except Exception:
        # jsonschema errors can contain entire source records.
        pass
    raise ValueError("Expected one approved, primary private phone")


def dated(row, item):
    for key in ("start", "end"):
        if row.get(key):
            item[key + "Date"] = iso(row[key])
    return item


def project(doc, consumer, *, catalog=None):
    """Project approved facts. Never serialize the source doc to a public artifact."""
    if consumer not in {"website", "application-helper", "resume-machine"}:
        raise ValueError("Unknown consumer")
    validate(doc)
    public = consumer == "website"
    audiences = {"public"} if public else {"professional", "public"}

    def allowed(record):
        return record["review"] == "approved" and record["visibility"] in audiences

    def rows(kind):
        return [row for row in doc.get(kind, []) if allowed(row)]

    achievements = {a["id"]: a["text"] for a in rows("achievements")}

    def highlights(row):
        return [achievements[k] for k in row.get("achievement_ids", []) if k in achievements]

    jobs = rows("work_experience")
    if consumer == "resume-machine":
        result = resume(doc["identity"], allowed, rows, highlights)
        if catalog is not None:
            result["skills"] = skill_views(rows("skills"), catalog)[0]
        return result

    entries, employers = [], set()
    for job in jobs:
        entry = work_fields(job)
        entry["currently_employed"] = job["end"] is None
        if public:
            entry.update(entry_id=job["public_slug"], highlights=highlights(job))
        else:
            # The current form filler still matches employers by name or alias.
            names = {job[k].strip().casefold() for k in ("company", "operator_alias") if k in job}
            if names & employers:
                raise ValueError("Application Helper cannot disambiguate these employers")
            employers.update(names)
            entry.update(entry_id=job["id"])
            entry.update(select(job, "industry", "location", "operator_alias", "is_remote", "domain"))
        entries.append(entry)
    if public and not entries:
        raise ValueError("No approved public experience to publish")
    return {"schema_version": WORK_SCHEMA, "entries": entries}


def resume(identity, allowed, rows, highlights):
    """Resume Machine candidate source sections, separate from job correlation output."""
    if not allowed(identity):
        raise ValueError("Resume Machine requires an approved professional identity")
    basics = select(identity, "name", "title", "image")
    for contact in rows("contact"):
        if contact.get("primary"):
            kind = contact["kind"]
            if kind == "address":
                address = contact["address"]
                basics["location"] = select(address, "city", "region")
                basics["location"]["countryCode"] = address["country"]
            else:
                basics["url" if kind == "website" else kind] = contact["value"]
    basics["profiles"] = [select(x, "network", "username", "url") for x in rows("profiles")]
    basics["summary"] = [{"name": x.get("variant", "Abstract"), "value": x["text"]}
                         for x in rows("narratives") if x["kind"] == "professional_summary"]
    result = {"basics": basics, "work": [], "education": [], "projects": [], "volunteer": [],
              "languages": [select(x, "language", "fluency") for x in rows("languages")]}
    for job in rows("work_experience"):
        item = select(job, "url", "location", "summary")
        item.update(name=job["company"], position=job["job_title"], highlights=highlights(job))
        result["work"].append(dated(job, item))
    for school in rows("education"):
        item = select(school, "institution", "url", "score", "courses")
        if "field_of_study" in school:
            item["area"] = school["field_of_study"]
        if "degree_name" in school or "degree_type" in school:
            item["studyType"] = school.get("degree_name") or school["degree_type"]
        result["education"].append(dated(school, item))
    for source, target, fields in (
        ("projects", "projects", ("id", "name", "description", "url", "type", "roles", "entity", "keywords")),
        ("volunteer_experience", "volunteer", ("id", "organization", "position", "url", "summary")),
    ):
        for row in rows(source):
            item = select(row, *fields)
            item["highlights"] = highlights(row)
            result[target].append(dated(row, item))
    for source, target, fields, date_key in (
        ("certifications", "certificates", ("name", "issuer", "url"), "date"),
        ("awards", "awards", ("title", "awarder", "summary"), "date"),
        ("publications", "publications", ("name", "publisher", "url", "summary"), "release_date"),
    ):
        result[target] = []
        for row in rows(source):
            item = select(row, *fields)
            if date_key in row:
                item["releaseDate" if date_key == "release_date" else "date"] = iso(row[date_key])
            result[target].append(item)
    expertise = [x["name"] for x in rows("expertise")]
    result["interests"] = [{"name": "Core Expertise", "keywords": expertise}] if expertise else []
    return result


def _catalog_for(skills, catalog):
    """Apply explicit vocabulary decisions to a copy of a source catalog."""
    result = deepcopy(catalog)
    terms, locations = {}, {}
    for group in result["groups"]:
        for subgroup in group["subgroups"]:
            slot = (group["group_id"], subgroup["subgroup_id"])
            if slot in locations:
                raise ValueError("Ambiguous catalog subgroup")
            locations[slot] = subgroup["facets"]
            for term in subgroup["facets"]:
                key = term["facet_id"]
                if key in terms:
                    raise ValueError("Ambiguous catalog facet")
                terms[key] = term
    names = set()
    for skill in skills:
        key = skill["id"]
        if key not in terms:
            if not skill.get("catalog_extension"):
                raise ValueError("Unresolved personal skill")
            location = skill["index_placement"]
            slot = (location["group_id"], location["subgroup_id"])
            if slot not in locations:
                raise ValueError("Unknown catalog subgroup")
            terms[key] = {"facet_id": key, "synonyms": []}
            locations[slot].append(terms[key])
        terms[key].update(select(skill, "facet_name", "facet_type"))
        if "facet_name" in skill:
            names.add(skill["facet_name"].casefold())
    # A standalone personal term must no longer resolve through an unrelated synonym.
    for term in terms.values():
        if names and "synonyms" in term:
            term["synonyms"] = [s for s in term["synonyms"] if s.casefold() not in names]
    return result


def skill_labels(skills, catalog):
    """Resolve only selected personal skills in the catalog's display order."""
    selected = {item["id"] for item in skills}
    return {term["facet_id"]: (term["facet_name"], group["group_name"])
            for group in _catalog_for(skills, catalog)["groups"]
            for subgroup in group["subgroups"] for term in subgroup["facets"]
            if term["facet_id"] in selected}


def skill_views(skills, catalog):
    """Resolve personal facet ids against the separate Resume Machine vocabulary."""
    catalog = _catalog_for(skills, catalog)
    personal = {item["id"]: item for item in skills}
    placement, summary = {}, []
    for group in catalog["groups"]:
        keywords = []
        for subgroup in group["subgroups"]:
            for term in subgroup["facets"]:
                key = term["facet_id"]
                if key not in personal:
                    continue
                placement[key] = (group["group_id"], subgroup["subgroup_id"])
                keywords.append(term["facet_name"])
        if keywords:
            summary.append({"name": group["group_name"], "keywords": keywords})
    # The personal index can revisit a subgroup later. Merging it would reorder skills.
    groups = []
    for key, skill in personal.items():
        group_id, subgroup_id = placement[key]
        if "index_placement" in skill:
            override = skill["index_placement"]
            group_id, subgroup_id = override["group_id"], override["subgroup_id"]
        item = select(skill, "since", "last_used", "proficiency", "experience_level",
                      "confidence_level", "skill_training")
        if not groups or groups[-1]["group_id"] != group_id:
            groups.append({"group_id": group_id, "subgroups": []})
        subgroups = groups[-1]["subgroups"]
        if not subgroups or subgroups[-1]["subgroup_id"] != subgroup_id:
            subgroups.append({"subgroup_id": subgroup_id, "facets": []})
        subgroups[-1]["facets"].append({"facet_id": key, **item})
    return summary, {"groups": groups}


def _professional_skills(doc):
    validate(doc)
    return [s for s in doc.get("skills", []) if s["review"] == "approved"
            and s["visibility"] in {"professional", "public"}]


def skill_catalog(doc, catalog):
    """Pair the index with the vocabulary of approved professional skills."""
    return _catalog_for(_professional_skills(doc), catalog)


def skill_index(doc, catalog):
    """Build the grouped skills-index input currently read by Application Helper."""
    return skill_views(_professional_skills(doc), catalog)[1]
