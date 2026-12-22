import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

import feed


class ExperienceTests(unittest.TestCase):
    def setUp(self):
        self.source = json.loads((feed.ROOT / "experience.json").read_text(encoding="utf-8"))
        self.entry = self.source["entries"][0]

    def test_work_projection_is_lossless_for_public_fields(self):
        bodies = feed.responses()
        self.assertEqual(bodies["/"], bodies["/experience.json"])
        self.assertEqual(json.loads(bodies["/"]), self.source)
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

    def test_build_only_publishes_feed_and_domain(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "_site"
            feed.build(output)
            self.assertEqual({p.name for p in output.iterdir()},
                             {"index.html", "experience.json", "resume.json", "CNAME"})
            for path, body in feed.responses().items():
                self.assertEqual((output / (path[1:] or "index.html")).read_bytes(), body)
            (output / "unexpected.txt").touch()
            with self.assertRaises(ValueError):
                feed.build(output)

    def test_http_surface(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), feed.FeedHandler) as server:
            server.bodies = feed.responses()
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                client = HTTPConnection(*server.server_address, timeout=3)
                for path, body in server.bodies.items():
                    for method in ("GET", "HEAD"):
                        client.request(method, path + "?test=1")
                        response = client.getresponse()
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.headers.get_content_type(), "application/json")
                        self.assertEqual(int(response.headers["Content-Length"]), len(body))
                        self.assertEqual(response.read(), body if method == "GET" else b"")
                for path in ("/cv", "/about", "/.git/config", "/../README.md"):
                    client.request("GET", path)
                    response = client.getresponse()
                    self.assertEqual(response.status, 404)
                    self.assertEqual(json.load(response), {"error": "Not found"})
                client.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
