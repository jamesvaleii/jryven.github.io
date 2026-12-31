"""Render or verify a private candidate. Never publish or write to the checkout."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import tempfile
from unicodedata import normalize

from contracts.biography.v1 import biography
import feed
from presentation import OPTIONAL, RECIPE, SECTIONS, decode, encode, slugify, named

STATE = Path.home() / ".local/state/platform/biography"


def sensitive_terms(doc, record_ids):
    identity = doc["identity"]
    tokens = [identity.get(k) for k in ("name", "given_name", "family_name", "preferred_name")]
    # Ordinary words can also be catalog IDs. Screen structured identifiers in prose.
    tokens.extend(key for key in record_ids if not key.isalpha())
    for row in doc.get("contact", []):
        tokens.append(row.get("value"))
        if row["kind"] == "phone":
            digits = re.sub(r"\D", "", row["value"])
            tokens.extend((digits, digits[-10:]))
        address = row.get("address", {})
        tokens.extend(address.get(k) for k in ("line1", "line2", "city", "postal_code"))
    for row in doc.get("profiles", []):
        tokens.extend([row.get("username"), row["url"], *row.get("aliases", [])])
    return {normalize("NFKC", value.strip()).casefold() for value in tokens if value and value.strip()}


def website(doc, catalog, recipe, *, selection=None, examples=None, topics=None):
    """Build a new document. A local preview does not change a record's audience."""
    biography.validate(doc)

    def allowed(row):
        if row["review"] != "approved":
            return False
        if selection is None:
            return row["visibility"] == "public"
        return row["id"] in selection

    def rows(section):
        return [row for row in doc.get(section, []) if allowed(row)]

    identity = doc["identity"]
    record_ids = {identity["id"]} | {row["id"] for group in doc.values()
                                     if isinstance(group, list) for row in group}
    result = {"identity": biography.select(identity, "title") if allowed(identity) else {},
              "contact": [biography.select(c, "kind", "value") for c in rows("contact")
                          if c["kind"] == "email" and c.get("primary")],
              "profiles": [], "narratives": [], "work_experience": []}
    results = {a["id"]: a["text"] for a in rows("achievements")}
    def topic(key):
        return (topics or {}).get(key) or slugify(" ".join(results[key].split()[:6]))

    linked_results = set()
    for job in rows("work_experience"):
        slug = job.get("public_slug")
        if selection is not None and not slug:
            slug = recipe["preview_slugs"].get(job["company"])
        if not slug or slug in record_ids:
            raise ValueError("Expected an independent website role slug")
        entry = biography.work_fields(job)
        entry.update(entry_id=slug, currently_employed=job["end"] is None)
        entry["highlights"] = named((topic(k), results[k]) for k in job.get("achievement_ids", [])
                                    if k in results)
        result["work_experience"].append(entry)
        linked_results.update(job.get("achievement_ids", []))

    # Project and expertise links must resolve to independently eligible records.
    skills = {s["id"]: s for s in rows("skills")}
    labels = biography.skill_labels(list(skills.values()), catalog) if skills else {}
    projects = rows("projects")
    examples_from = {r["id"] for r in projects + rows("work_experience") + rows("achievements")}
    for key, (required, optional) in SECTIONS.items():
        fields = (required + " " + optional).split()
        if key == "skills":
            items = []
            for skill_id, (name, category) in labels.items():
                skill = skills[skill_id]
                item = {"name": name, "category": category}
                item.update(biography.select(skill, "since"))
                items.append(item)
        elif key == "expertise":
            items = []
            for area in rows(key):
                related = [labels[k][0] for k in area["skill_ids"] if k in labels]
                if not related:
                    continue
                item = {"name": area["name"], "skills": related}
                example = (examples or {}).get(area["id"])
                if example and example["record"] in examples_from:
                    item["example"] = example["text"]
                items.append(item)
        elif key == "projects":
            items = []
            for project in projects:
                item = {"title": project["name"], "type": "project"}
                if project.get("type"):
                    item["format"] = project["type"]
                if project.get("status"):
                    status = project["status"]
                    item["status"] = "active" if status == "in_development" else status
                item.update(biography.select(project, "description", "start", "end"))
                items.append(item)
        elif key == "achievements":
            items = [{"topic": topic(k), "text": text} for k, text in results.items()
                     if k not in linked_results]
        else:
            source = rows(key)
            if key == "profiles":
                source = [p for p in source if p["network"] in recipe["profiles"]]
            if key == "narratives":
                source = [p for p in source if p["kind"] in recipe["narratives"]]
            items = [biography.select(row, *fields) for row in source]
        if items or key not in OPTIONAL:
            result[key] = items
    # Catalog IDs can be the literal public term, for example html5 and HTML5.
    displayed_ids = {key for key, (label, _) in labels.items() if key.casefold() == label.casefold()}
    feed.render(result, sensitive_terms(doc, record_ids - displayed_ids))
    return encode(result)


def digest(data):
    return sha256(data).hexdigest()


def put(path, data):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def derive(*, write=False, preview=False, reviewed_sha256=None, recipe_path=RECIPE, state=STATE):
    if reviewed_sha256 is not None and (preview or not re.fullmatch("[0-9a-f]{64}", reviewed_sha256)):
        raise ValueError("Expected a reviewed snapshot digest for production only")
    recipe_bytes = recipe_path.read_bytes()
    recipe = decode(recipe_bytes)
    src = Path(recipe["source"]).expanduser()
    catalog = Path(recipe["catalog"]).expanduser()
    if recipe["target"] != "site.json":
        raise ValueError("Unexpected target")
    raw = biography.private_bytes(src)
    inputs = [{"path": str(src), "sha256": digest(raw)}]
    selection = None
    examples = None
    topics = None
    if preview or reviewed_sha256 is not None:
        path = state / "selection.json"
        selected = biography.private_bytes(path)
        grant = decode(selected)
        if grant["source_sha256"] != digest(raw) or not isinstance(grant["records"], list):
            raise ValueError("Selection does not match this revision")
        # Only preview can use private record selection. Production always
        # re-selects approved public records and independently checks the bytes.
        if preview:
            selection = set(grant["records"])
        examples = grant.get("expertise_examples")
        topics = grant.get("achievement_topics")
        inputs.append({"path": str(path), "sha256": digest(selected)})
    doc = decode(raw)
    vocabulary = catalog.read_bytes()
    if not any(s.get("sha256") == digest(vocabulary) and s["kind"] == "resume-machine"
               for s in doc.get("sources", [])):
        raise ValueError("Skills catalog does not match the reviewed source")
    inputs.append({"path": str(catalog), "sha256": digest(vocabulary)})
    data = website(doc, decode(vocabulary), recipe, selection=selection, examples=examples, topics=topics)
    if reviewed_sha256 is not None and digest(data) != reviewed_sha256:
        raise ValueError("Production differs from the reviewed snapshot")
    folder = state / ("preview" if preview else "website")
    target, receipt = folder / recipe["target"], folder / "current.json"
    if write:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (folder.resolve() != folder or folder.stat().st_uid != os.getuid()
            or stat.S_IMODE(folder.stat().st_mode) != 0o700):
        raise ValueError("Expected a private output directory")
    for path in (receipt, target):
        if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1
                                or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077)):
            raise ValueError("Unsafe output or receipt")
    # Keep Voyante lineage information private, including input hashes and paths.
    code = [Path(__file__), Path(biography.__file__), RECIPE.with_name("biography.schema.json"),
            Path(feed.__file__), Path(feed.presentation.__file__)]
    evidence = {"schema_version": 1, "recipe": str(recipe_path), "recipe_sha256": digest(recipe_bytes),
                "renderer_sha256": digest(b"".join(p.read_bytes() for p in code)),
                "revision": doc["revision"], "audience": folder.name,
                "outputs": [{"target": str(target), "kind": "derived", "method": "website",
                             "sources": inputs,
                             "output_sha256": digest(data), "output_bytes": len(data)}]}
    if reviewed_sha256 is not None:
        evidence["reviewed_sha256"] = reviewed_sha256
    if write:
        if target.exists() or receipt.exists():
            previous = decode(receipt.read_bytes())
            if "reviewed_sha256" in previous and reviewed_sha256 is None:
                raise ValueError("A reviewed snapshot requires a reviewed replacement")
            prior = previous["outputs"][0]
            if prior["target"] != str(target) or prior["output_sha256"] != digest(target.read_bytes()):
                raise ValueError("Unexpected local edit to derived file")
        if any(digest(Path(item["path"]).read_bytes()) != item["sha256"] for item in inputs):
            raise ValueError("Source changed during derivation")
        put(target, data)
        put(receipt, encode(evidence))
    if target.read_bytes() != data or receipt.read_bytes() != encode(evidence):
        raise ValueError("Stale output or receipt")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Install into private operator state")
    audience = parser.add_mutually_exclusive_group()
    audience.add_argument("--preview", action="store_true", help="Use private revision-bound selection")
    audience.add_argument("--reviewed-sha256", help="Require exact reviewed bytes with public records only")
    args = parser.parse_args()
    try:
        output = derive(write=args.write, preview=args.preview, reviewed_sha256=args.reviewed_sha256)
    except Exception as exc:
        # Never print a schema traceback, record value or contact detail.
        parser.exit(1, f"Biography derivation failed ({type(exc).__name__}). Check private inputs, audience and receipt.\n")
    print(f"Verified {output} and its private receipt")
