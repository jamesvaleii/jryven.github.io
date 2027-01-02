import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

import feed


class ExperienceTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads((feed.ROOT / "site.json").read_text(encoding="utf-8"))
        self.source = {"schema_version": feed.VERSION,
                       "entries": [{**j, "highlights": list(j["highlights"].values())}
                                   for j in self.snapshot["work_experience"]]}
        self.entry = self.source["entries"][0]

    def test_work_projection_is_lossless_for_public_fields(self):
        bodies = feed.responses()
        self.assertEqual(bodies["/"], bodies["/biography.json"])
        self.assertEqual(json.loads(bodies["/experience.json"]), self.source)
        display = json.loads(bodies["/"])
        self.assertEqual(display["identity"], self.snapshot["identity"])
        for key in ("contact", "profiles", "narratives", "volunteer_experience",
                    "education", "skills", "expertise"):
            self.assertIsInstance(display[key], dict)
            self.assertEqual(len(display[key]), len(self.snapshot[key]))
        self.assertEqual(len(display.get("certifications", {})), len(self.snapshot.get("certifications", [])))
        self.assertEqual(list(display["work_experience"]), [j["entry_id"] for j in self.source["entries"]])
        for job in self.source["entries"]:
            role = display["work_experience"][job["entry_id"]]
            self.assertEqual(role, {"company": job["company"], "job_title": job["job_title"],
                                    "start": feed.iso_date(job["start"]),
                                    "end": feed.iso_date(job["end"]) if job["end"] else None,
                                    "summary": job["summary"]})
        self.assertEqual(list(display.get("achievements", {}).values()),
                         [{"company": j["company"], "text": h}
                          for j in self.source["entries"] for h in j["highlights"]]
                         + [{"text": row["text"]} for row in self.snapshot.get("achievements", [])])
        self.assertEqual(self.source["schema_version"], "application-helper.data.work-experience/v1")
        work = json.loads(bodies["/resume.json"])["work"]
        self.assertEqual(len(work), len(self.source["entries"]))
        for job, item in zip(self.source["entries"], work):
            self.assertEqual(item["name"], job["company"])
            self.assertEqual(item["position"], job["job_title"])
            self.assertEqual(item["summary"], job["summary"])
            self.assertEqual(item["highlights"], job["highlights"])
            self.assertEqual(item.get("endDate") is None, job["currently_employed"])

    def test_precision_and_current_role(self):
        self.entry.update(start={"year": 2022, "month": 8, "precision": "month"},
                          end=None, currently_employed=True)
        work = feed.resume_view(self.source)["work"][0]
        self.assertEqual(work["startDate"], "2022-08")
        self.assertNotIn("endDate", work)
        self.assertEqual(feed.iso_date({"year": 2011, "precision": "year"}), "2011")
        self.assertEqual(feed.iso_date({"year": 2024, "month": 2, "day": 29,
                                        "precision": "day"}), "2024-02-29")

    def test_reject_invalid_dates_and_flags(self):
        self.entry.update(start={"year": 2022, "precision": "year"}, currently_employed=False)
        for end in (None, {"year": 2021, "precision": "year"},
                    {"year": 2024, "month": 13, "precision": "month"},
                    {"year": 2025, "month": 2, "day": 29, "precision": "day"}):
            with self.subTest(end=end), self.assertRaises(ValueError):
                self.entry["end"] = end
                feed.resume_view(self.source)

    def test_reject_extra_fields_even_inside_dates(self):
        for target, key in ((self.source, "facts"), (self.entry, "evidence"),
                            (self.entry["start"], "provenance")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                target[key] = "private"
                feed.resume_view(self.source)
            del target[key]

    def test_reject_duplicate_ids_and_markup(self):
        self.source["entries"].append(self.entry)
        with self.assertRaises(ValueError):
            feed.resume_view(self.source)
        self.source["entries"].pop()
        self.entry["highlights"] = ["<strong>Example</strong>"]
        with self.assertRaises(ValueError):
            feed.resume_view(self.source)

    def test_build_only_publishes_reviewed_pages_feeds_and_domain(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "_site"
            feed.build(output)
            feed.build(output)
            self.assertEqual({p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()},
                             {"index.html", "cv/index.html", "biography.json", "experience.json",
                              "resume.json", "CNAME"})
            self.assertEqual((output / "CNAME").read_bytes(), b"www.jamesvaleii.com")
            for path, body in feed.responses().items():
                if path.endswith(".json"):
                    self.assertEqual((output / path[1:]).read_bytes(), body)
            for route, page in (("/", "biography"), ("/cv/", "cv")):
                content = (output / route[1:] / "index.html").read_text(encoding="utf-8")
                self.assertIn(f'<body data-page="{page}">', content)
                self.assertIn(f'rel="canonical" href="https://www.jamesvaleii.com{route}"', content)
                self.assertIn(f'property="og:url" content="https://www.jamesvaleii.com{route}"', content)
                self.assertRegex(content, r'<a href="/"[^>]*>Biography</a>')
                self.assertRegex(content, r'<a href="/cv/"[^>]*>CV</a>')
                self.assertNotIn("voyante-annotation", content)
            for name in ("unexpected.txt", "cv/extra.html"):
                (output / name).touch()
                with self.assertRaises(ValueError):
                    feed.build(output)
                (output / name).unlink()

    def test_build_refuses_stale_page_data(self):
        biography = json.loads(feed.responses()["/biography.json"])
        cv = {k: v for k, v in biography.items() if k not in {"expertise", "projects"}}
        with self.assertRaisesRegex(ValueError, "index.html"):
            feed.public_page("index.html", cv)
        with self.assertRaisesRegex(ValueError, "cv.html"):
            feed.public_page("cv.html", biography)

    def test_build_refuses_linked_outputs_before_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "_site"
            output.mkdir()
            sentinel = Path(folder) / "unchanged"
            sentinel.write_bytes(b"initial")
            (output / "cv").symlink_to(folder, target_is_directory=True)
            with self.assertRaises(ValueError):
                feed.build(output)
            self.assertFalse((Path(folder) / "index.html").exists())
            (output / "cv").unlink()
            (output / "cv").mkdir()
            for target in (output / "resume.json", output / "cv/index.html"):
                for link in (target.symlink_to, target.hardlink_to):
                    with self.subTest(link=link.__name__, target=target):
                        link(sentinel)
                        with self.assertRaises(ValueError):
                            feed.build(output)
                        self.assertEqual(sentinel.read_bytes(), b"initial")
                        self.assertFalse((output / "index.html").exists())
                        target.unlink()

    def test_http_surface(self):
        with feed.FeedServer(("127.0.0.1", 0), feed.FeedHandler) as server:
            server.bodies = feed.public_responses()
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                client = HTTPConnection(*server.server_address, timeout=3)
                routes = {**server.bodies, "/cv": server.bodies["/cv/"]}
                for path, body in routes.items():
                    for method in ("GET", "HEAD"):
                        client.request(method, path + "?test=1")
                        response = client.getresponse()
                        self.assertEqual(response.status, 200)
                        mime = "application/json" if path.endswith(".json") else "text/html"
                        self.assertEqual(response.headers.get_content_type(), mime)
                        self.assertEqual(int(response.headers["Content-Length"]), len(body))
                        self.assertEqual(response.read(), body if method == "GET" else b"")
                for path in ("/preview/cv.html", "/about", "/.git/config", "/../README.md",
                             "/site.json", "/bio.json", "/current.json", "/selection.json"):
                    client.request("GET", path)
                    response = client.getresponse()
                    self.assertEqual(response.status, 404)
                    self.assertEqual(json.load(response), {"error": "Not found"})
                server.private_preview = True
                server.bodies = feed.responses()
                client.request("GET", "/cv/")
                response = client.getresponse()
                self.assertEqual(response.status, 404)
                self.assertEqual(json.load(response), {"error": "Not found"})
                client.request("GET", "/")
                response = client.getresponse()
                self.assertEqual(response.headers.get_content_type(), "application/json")
                self.assertEqual(response.read(), server.bodies["/biography.json"])
                client.request("GET", "/biography.json")
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Cache-Control"], "private, no-store")
                self.assertEqual(response.headers["Cross-Origin-Resource-Policy"], "same-origin")
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                self.assertNotIn("Access-Control-Allow-Origin", response.headers)
                self.assertEqual(response.read(), server.bodies["/biography.json"])
                for headers in ({"Host": "example.invalid"}, {"Origin": "https://example.invalid"}):
                    client.request("GET", "/", headers=headers)
                    response = client.getresponse()
                    self.assertEqual(response.status, 403)
                    self.assertNotIn(server.bodies["/"], response.read())
                client.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
