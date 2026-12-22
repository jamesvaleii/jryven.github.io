"""Build the public experience feeds or preview them on loopback."""

import argparse
import json
import re
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
VERSION = "application-helper.data.work-experience/v1"
FIELDS = {"entry_id", "company", "job_title", "start", "end",
          "currently_employed", "summary", "highlights"}


def iso_date(value):
    """Keep the precision of a public Application Helper date in JSON Resume."""
    if not isinstance(value, dict):
        raise ValueError("Expected a date object")
    precision = value.get("precision")
    parts = {"year": ("year",), "month": ("year", "month"),
             "day": ("year", "month", "day")}.get(precision)
    if not parts or set(value) != {"precision", *parts}:
        raise ValueError("Date fields must match precision")
    if any(type(value[key]) is not int for key in parts):
        raise ValueError("Expected integer date parts")
    day = date(value["year"], value.get("month", 1), value.get("day", 1))
    return day.isoformat()[:{"year": 4, "month": 7, "day": 10}[precision]]


def resume_view(feed):
    """Validate the narrower public subset before anything can be served."""
    if (not isinstance(feed, dict) or set(feed) != {"schema_version", "entries"}
            or feed["schema_version"] != VERSION
            or not isinstance(feed["entries"], list) or not feed["entries"]):
        raise ValueError("Expected a nonempty work-experience/v1 section")

    work = []
    ids = set()
    for entry in feed["entries"]:
        if not isinstance(entry, dict) or set(entry) != FIELDS:
            raise ValueError("Only the reviewed public work fields are permitted")
        key = entry["entry_id"]
        if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", key) or key in ids:
            raise ValueError("Each entry needs a unique slug")
        ids.add(key)
        if not isinstance(entry["highlights"], list):
            raise ValueError(f"{key}: expected a list of highlights")
        for text in (entry["company"], entry["job_title"], entry["summary"], *entry["highlights"]):
            if not isinstance(text, str) or not text.strip() or "<" in text or ">" in text:
                raise ValueError(f"{key}: expected nonempty plain text")
        if entry["currently_employed"] is not (entry["end"] is None):
            raise ValueError(f"{key}: only current roles have a null end")
        item = {
            "name": entry["company"],
            "position": entry["job_title"],
            "startDate": iso_date(entry["start"]),
            "summary": entry["summary"],
            "highlights": entry["highlights"],
        }
        if entry["end"] is not None:
            end = iso_date(entry["end"])
            start = item["startDate"]
            shared = min(len(start), len(end))
            if end[:shared] < start[:shared]:
                raise ValueError(f"{key}: end precedes start")
            item["endDate"] = end
        work.append(item)
    return {"work": work}


def responses():
    feed = json.loads((ROOT / "experience.json").read_text(encoding="utf-8"))
    resume = resume_view(feed)

    def encode(data):
        return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()

    experience = encode(feed)
    return {"/": experience, "/experience.json": experience, "/resume.json": encode(resume)}


def build(output):
    bodies = responses()
    # Refuse a dirty output directory so stale or private files cannot be uploaded.
    output.mkdir(exist_ok=True)
    files = {"index.html": bodies["/"], "experience.json": bodies["/experience.json"],
             "resume.json": bodies["/resume.json"], "CNAME": (ROOT / "CNAME").read_bytes()}
    if output.is_symlink() or any(p.is_symlink() or p.name not in files for p in output.iterdir()):
        raise ValueError("Unexpected files or symlinks in the publish directory")
    for name, body in files.items():
        (output / name).write_bytes(body)


class FeedHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.server.bodies.get(urlsplit(self.path).path)
        self.send_response(200 if body is not None else 404)
        if body is None:
            body = b'{"error":"Not found"}\n'
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_HEAD = do_GET


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "serve"])
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.command == "build":
        build(ROOT / "_site")
    else:
        with ThreadingHTTPServer(("127.0.0.1", args.port), FeedHandler) as server:
            server.bodies = responses()
            print(f"Serving http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
