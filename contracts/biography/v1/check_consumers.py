"""Offline integration checks. Run with Application Helper's Python environment."""

import argparse
import json
from pathlib import Path
import sys
import tempfile


HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--helper", type=Path, required=True, help="Application Helper checkout")
    parser.add_argument("--resume-schema", type=Path, help="Local JSON Resume v1.0.0 schema")
    args = parser.parse_args()
    skill = args.helper.resolve() / "skills/run-application-helper"
    if not (skill / "scripts/application_helper_synthetic.py").is_file():
        parser.error("--helper must contain the Application Helper synthetic source builder")

    # Keep the consumer checkout read-only and resolve schema references locally.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE.parents[2]))
    import feed
    from biography import project
    from jsonschema import Draft4Validator, Draft202012Validator
    from referencing import Registry

    sys.path.insert(0, str(skill / "scripts"))
    import application_helper_resume_machine as adapter
    import application_helper_sources as sources
    from application_helper_synthetic import make_source

    doc = json.loads((HERE / "example.json").read_text(encoding="utf-8"))
    site = project(doc, "website")
    helper = project(doc, "application-helper")
    resume = project(doc, "resume-machine")
    if not (isinstance(resume.get("basics"), dict) and isinstance(resume.get("work"), list)
            and isinstance(resume.get("education"), list)):
        raise ValueError("Missing Resume Machine adapter inputs")

    work_schema = sources.read(skill / "schemas/data-work-experience.schema.json")
    validator = Draft202012Validator(work_schema, registry=Registry())
    validator.validate(site)
    validator.validate(helper)
    public_resume = feed.resume_view(site)
    if args.resume_schema:
        Draft4Validator(sources.read(args.resume_schema), registry=Registry()).validate(public_resume)
        print("Passed JSON Resume v1.0.0 validation for the public work projection.")

    with tempfile.TemporaryDirectory() as directory:
        path = make_source(directory, history={"work_experience": helper["entries"]})
        source = sources.read(path)
        normalized = sources.check_sources(source)
        if (not helper["entries"] or source["work_experience"] != helper
                or normalized["profile"]["typed_facts"]["work_experience"] != helper["entries"]):
            raise ValueError("Application Helper did not preserve the synthetic work history")

        # Use a separate fictional capture to exercise the actual Resume Machine reader.
        # Leave the composed artifact and its attachment approvals untouched.
        import shutil
        capture = Path(directory) / "reader-fixture"
        shutil.copytree(Path(directory) / "capture", capture)
        name = "data/source/resume.source.json"
        (capture / name).write_text(json.dumps(resume), encoding="utf-8")
        manifest = sources.read(capture / "capture.json")
        for item in manifest["files"]:
            if item["path"] == name:
                item["sha256"] = sources.digest(capture / name)
        (capture / "capture.json").write_text(json.dumps(manifest), encoding="utf-8")
        overlay = sources.read(Path(directory) / "approved-overrides.json")
        for row in overlay["work_experience"]["entries"]:
            row.pop("job_title", None)
            row.pop("summary", None)
        overrides = Path(directory) / "reader-fixture.json"
        overrides.write_text(json.dumps(overlay), encoding="utf-8")
        profile = adapter.build_profile(capture, overrides)
        actual = profile["typed_facts"]["work_experience"]
        for job, expected in zip(actual, helper["entries"], strict=True):
            for key in ("company", "job_title", "summary", "start", "end"):
                if job.get(key) != expected.get(key):
                    raise ValueError(f"Resume Machine adapter mismatch for {key}")
    print("Passed website validation, Resume Machine adapter import and Application Helper round trip.")


if __name__ == "__main__":
    main()
