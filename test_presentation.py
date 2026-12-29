import json
import unittest

import feed
import presentation


class WebsiteTests(unittest.TestCase):
    def setUp(self):
        # Section tests must not inherit links or personal details from a release.
        self.site = {name: [] for name in presentation.REQUIRED}
        self.site.update(identity={}, work_experience=[{
            "entry_id": "example-studio", "company": "Example Studio", "job_title": "Designer",
            "start": {"year": 2022, "month": 8, "precision": "month"},
            "end": None, "currently_employed": True, "summary": "Designed maps.",
            "highlights": {"wayfinding": "Added transfer signs."},
        }])

    def test_always_omitted_and_optional_sections(self):
        for name in ("languages", "claims", "sources", "revision", "visibility",
                     "review", "source_refs", *presentation.OPTIONAL):
            with self.subTest(name=name), self.assertRaises(ValueError):
                feed.render({**self.site, name: []})

    def test_no_freeform_objects_or_private_metadata(self):
        for name, data in (
                ("identity", {"name": "Alex"}), ("contact", [{"kind": "phone"}]),
                ("profiles", [{"network": "GitHub", "username": "user"}]),
                ("profiles", [{"network": "Unlisted"}]),
                ("narratives", [{"kind": "goals", "text": "A goal"}]),
                ("skills", [{"name": "Maps", "since": "2020"}]),
                ("projects", [{"title": "Map", "type": "project", "description": {"source_refs": []}}]),
                ("education", [{"institution": "College", "end":
                                {"precision": "year", "year": 2020, "review": "approved"}}])):
            with self.subTest(name=name), self.assertRaises(ValueError):
                feed.render({**self.site, name: data})
        with self.assertRaises(ValueError):
            presentation.decode('{"identity": {}, "identity": {}}')

    def test_prose_is_checked_on_every_route(self):
        for text in ("first@example.invalid", "info%40example.invalid", "+1 (555) 555-0102",
                     "555‑555‑0102", "phone5555550102", "21 Main Street", "https://example.invalid",
                     "<script>hello</script>", "/home/person/notes", "555/555/0102"):
            self.site["work_experience"][0]["highlights"] = {"example": text}
            with self.subTest(text=text), self.assertRaises(ValueError):
                feed.render(self.site)

    def test_date_order_uses_shared_precision(self):
        year = {"precision": "year", "year": 2025}
        month = {"precision": "month", "year": 2025, "month": 3}
        for section, record, start, end in (
                ("education", {"institution": "College"}, "start", "end"),
                ("certifications", {"name": "Maps", "issuer": "College"}, "date", "expires")):
            with self.subTest(section=section):
                record.update({start: month, end: year})
                feed.render({**self.site, section: [record]})
                record[end] = {**year, "year": 2024}
                with self.assertRaises(ValueError):
                    feed.render({**self.site, section: [record]})

    def test_contact_and_profile_exceptions_cannot_escape_their_fields(self):
        for url in ("https://github.com.evil.invalid/user", "https://github.com/user/repo",
                    "https://github.com/user?email=sample", "http://github.com/user",
                    "https://www.linkedin.com/in/user/", "https://github.com/5555550102"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                feed.render({**self.site, "profiles": [{"network": "GitHub", "url": url}]})
        for value in ("1234567890", "info@example.invalid\n5555550102", "tel:+15555550102",
                      "first@example.invalid,other@example.invalid", "5555550102@example.invalid"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                feed.render({**self.site, "contact": [{"kind": "email", "value": value}]})
        with self.assertRaises(ValueError):
            feed.render({**self.site, "expertise": [{"name": "Maps", "skills": ["Missing"]}]})

    def test_optional_sections_only_contain_display_content(self):
        self.site.update(certifications=[{"name": "Mapping", "issuer": "Example"}],
                         projects=[{"title": "Map", "type": "project", "description": "Shows bike paths."}],
                         publications=[{"name": "Atlas"}], awards=[{"title": "Design prize"}],
                         interests=[{"name": "Cycling"}])
        output = json.loads(feed.render(self.site)["/"])
        for key in ("certifications", "projects", "publications", "awards", "interests"):
            self.assertEqual(list(output[key].values()), self.site[key])

    def test_descriptive_keys_and_skill_allowlist(self):
        node = {"name": "Node.js", "category": "Frameworks"}
        api = {"name": "FastAPI", "category": "Frameworks", "since": "2025"}
        self.site.update(skills=[node, api], expertise=[{"name": "API design",
                                                        "skills": ["FastAPI", "Node.js"]}])
        display = json.loads(feed.render(self.site)["/"])
        self.assertEqual(display["skills"], {"node-js": node, "fastapi": api})
        self.assertEqual(display["expertise"]["api-design"]["skills"],
                         {"fastapi": "FastAPI", "node-js": "Node.js"})
        self.assertEqual(display["work_experience"]["example-studio"]["start"], "2022-08")
        self.assertIn("example-studio-wayfinding", display["achievements"])
        for key, value in (("years_experience", 5), ("proficiency", "Advanced"), ("projects", ["Map"])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                feed.render({**self.site, "skills": [{**node, key: value}, api]})

    def test_collisions_and_numeric_or_empty_keys_fail_closed(self):
        for names in (("Node.js", "Node JS"), ("2025",), ("!?",), ("One (API)", "One (app)")):
            self.site["skills"] = [{"name": name, "category": "Frameworks"} for name in names]
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, "slug"):
                feed.render(self.site)

    def test_project_state_and_internal_fields_rejected(self):
        project = {"title": "Map", "type": "project", "description": "Shows bike paths."}
        for key, value in (("status", "approved"), ("type", "case_study"), ("format", "internal"), ("paths", {}),
                           ("health", "ok"), ("review", "approved"), ("id", "private")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                feed.render({**self.site, "projects": [{**project, key: value}]})
