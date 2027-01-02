"""Build the public biography, CV and feeds or preview them on loopback."""

import argparse
import html
import re
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import presentation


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
            presentation.check_range(item["startDate"], end)
            item["endDate"] = end
        work.append(item)
    return {"work": work}


def render(doc, forbidden=()):
    if not isinstance(doc, dict) or not isinstance(doc.get("work_experience"), list):
        raise ValueError("Expected a biography presentation")
    entries = []
    for job in doc["work_experience"]:
        if not isinstance(job, dict) or not isinstance(job.get("highlights"), dict):
            raise ValueError("Expected work highlights keyed by topic")
        highlights = presentation.named(job["highlights"].items())
        entries.append({**job, "highlights": list(highlights.values())})
    feed = {"schema_version": VERSION, "entries": entries}
    resume = resume_view(feed)
    presentation.check(doc, iso_date, forbidden)
    biography = presentation.encode(presentation.display(doc, iso_date))
    return {"/": biography, "/biography.json": biography,
            "/experience.json": presentation.encode(feed), "/resume.json": presentation.encode(resume)}


def responses(snapshot=ROOT / "site.json"):
    if snapshot.is_symlink() or not snapshot.is_file():
        raise ValueError("Expected a regular presentation file")
    return render(presentation.decode(snapshot.read_bytes()))


def public_page(name, expected):
    """Check the standalone page against the release data before adapting its links."""
    path = ROOT / "preview" / name
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular page: {name}")
    page = path.read_text(encoding="utf-8")
    blocks = re.findall(r'<pre id="data"[^>]*>(.*?)</pre>', page, re.DOTALL)
    if len(blocks) != 1 or presentation.decode(html.unescape(blocks[0])) != expected:
        raise ValueError(f"{name} does not match the approved biography")

    # Keep the source pages navigable on file:// and publish clean URLs on Pages.
    page = page.replace('href="index.html"', 'href="/"').replace('href="cv.html"', 'href="/cv/"')
    return page.encode("utf-8")


def public_responses():
    bodies = responses()
    biography = presentation.decode(bodies["/biography.json"])
    cv = {k: v for k, v in biography.items() if k not in {"projects", "expertise"}}
    bodies["/"] = public_page("index.html", biography)
    bodies["/cv/"] = public_page("cv.html", cv)
    return bodies


def build(output):
    bodies = public_responses()
    # Refuse a dirty output directory so stale or private files cannot be uploaded.
    output.mkdir(exist_ok=True)
    files = {path[1:] + ("index.html" if path.endswith("/") else ""): body
             for path, body in bodies.items()}
    domain = ROOT / "CNAME"
    if domain.is_symlink() or domain.read_bytes().strip() != b"www.jamesvaleii.com":
        raise ValueError("Unexpected custom domain")
    files["CNAME"] = b"www.jamesvaleii.com"
    for folder in (output, output / "cv"):
        if folder.is_symlink():
            raise ValueError("Unexpected files or symlinks in the publish directory")
        if not folder.exists():
            continue
        for path in folder.iterdir():
            if path == output / "cv" and path.is_dir():
                continue
            if (path.is_symlink() or path.relative_to(output).as_posix() not in files
                    or not path.is_file() or path.stat().st_nlink != 1):
                raise ValueError("Unexpected files or symlinks in the publish directory")
    (output / "cv").mkdir(exist_ok=True)
    for name, body in files.items():
        (output / name).write_bytes(body)


class FeedServer(ThreadingHTTPServer):
    # A burst of parallel requests can exceed the five-slot default on Python 3.14.
    request_queue_size = 128


class FeedHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        private = getattr(self.server, "private_preview", False)
        if private:
            authority = f"127.0.0.1:{self.server.server_port}"
            if (self.headers.get("Host") != authority or
                    self.headers.get("Origin", "http://" + authority) != "http://" + authority):
                self.send_error(403)
                return
        else:
            path = {"/index.html": "/", "/cv": "/cv/", "/cv/index.html": "/cv/"}.get(path, path)
        body = self.server.bodies.get(path)
        is_page = not private and body is not None and path in {"/", "/cv/"}
        self.send_response(200 if body is not None else 404)
        if body is None:
            body = b'{"error":"Not found"}\n'
        mime = "text/html" if is_page else "application/json"
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        if not private:
            self.send_header("Access-Control-Allow-Origin", "*")
        else:
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_HEAD = do_GET


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "serve"])
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--preview", type=Path, help="Filtered candidate for loopback only")
    args = parser.parse_args()
    if args.command == "build":
        if args.preview:
            parser.error("--preview is restricted to serve")
        build(ROOT / "_site")
    else:
        with FeedServer(("127.0.0.1", args.port), FeedHandler) as server:
            server.private_preview = args.preview is not None
            server.bodies = responses(args.preview) if args.preview else public_responses()
            print(f"Serving http://127.0.0.1:{server.server_port}/", flush=True)
            server.serve_forever()
