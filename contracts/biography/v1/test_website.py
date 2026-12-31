"""Run from the repository root with the other private contract tests."""

from pathlib import Path
import tempfile
import unittest

import derive
import feed
from contracts.biography.v1 import biography
from presentation import decode, encode


class PrivateWebsiteTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.state = Path(td.name).resolve()
        self.source = self.state / "bio.json"
        catalog = self.state / "catalog.json"
        catalog.write_bytes(encode({"groups": [{"group_id": "transport", "group_name": "Travel",
            "subgroups": [{"subgroup_id": "maps", "facets": [
                {"facet_id": "map_design", "facet_name": "Map design"}]}]}]}))
        self.recipe = self.state / "website.json"
        policy = decode(derive.RECIPE.read_bytes())
        policy.update(source=str(self.source), catalog=str(catalog))
        self.recipe.write_bytes(encode(policy))
        self.person = decode(Path(__file__).with_name("example.json").read_bytes())
        self.person["sources"].append({"id": "terms", "kind": "resume-machine",
            "reference": "local", "sha256": derive.digest(catalog.read_bytes())})
        self.phone = {**self.person["contact"][0], "id": "number", "kind": "phone",
                      "visibility": "private", "value": "+1 (555) 555-0102"}
        self.person["contact"].append(self.phone)
        self.save()

    def save(self):
        self.source.write_bytes(encode(self.person))
        self.source.chmod(0o600)

    def select(self, *ids):
        path = self.state / "selection.json"
        path.write_bytes(encode({"source_sha256": derive.digest(self.source.read_bytes()), "records": ids}))
        path.chmod(0o600)

    def run_render(self, **options):
        return derive.derive(state=self.state, recipe_path=self.recipe, **options)

    def test_private_template_phone(self):
        self.assertEqual(biography.cover_letter_phone(self.source), self.phone["value"])
        for key, value in (("primary", False), ("visibility", "public"), ("review", "draft")):
            old = self.phone[key]
            self.phone[key] = value
            self.save()
            with self.assertRaises(ValueError):
                biography.cover_letter_phone(self.source)
            self.phone[key] = old
        self.source.chmod(0o644)
        with self.assertRaises(ValueError):
            biography.cover_letter_phone(self.source)

    def test_public_only_and_no_metadata(self):
        path = self.run_render(write=True)
        self.assertEqual(path, self.run_render())
        views = feed.responses(path)
        for route, raw in views.items():
            with self.subTest(route=route):
                for value in ("source_refs", "gain_01", "role_01", "visibility", "approved", "review",
                              "example.invalid", "Alex Example", "555", "languages", "claims", "sources"):
                    self.assertNotIn(value, raw.decode())
        self.assertEqual(len(decode(views["/"])["achievements"]), 1)
        self.assertNotIn("entry_id", decode(views["/"])["work_experience"]["example-studio"])
        self.assertNotIn("projects", decode(views["/"]))
        self.assertEqual(decode(views["/experience.json"]), biography.project(self.person, "website"))

    def test_private_selection_keeps_original_visibility_and_checks_links(self):
        self.person["work_experience"][0]["visibility"] = "private"
        self.save()
        self.select("role_01", "gain_02", "map_design", "expertise_01", "focus_01", "language_01")
        target = self.run_render(preview=True, write=True)
        display = decode(feed.responses(target)["/"])
        self.assertEqual(display["skills"], {"map-design": {"name": "Map design", "category": "Travel",
                                                             "since": "2021"}})
        self.assertEqual(display["expertise"], {"transit-cartography": {"name": "Transit cartography",
                                               "skills": {"map-design": "Map design"}}})
        self.assertEqual(display["narratives"], {})
        self.assertNotIn("languages", display)
        self.assertEqual([a["text"] for a in display["achievements"].values()],
                         [self.person["achievements"][1]["text"]])
        self.assertEqual(decode(self.source.read_bytes()), self.person)
        with self.assertRaises(ValueError):
            self.run_render(write=True)
        self.assertFalse((self.state / "website").exists())
        self.person["revision"] += 1
        self.save()
        with self.assertRaises(ValueError):
            self.run_render(preview=True, write=True)

    def test_email_and_profile_have_narrow_exceptions(self):
        profile = {"id": "profile", "network": "GitHub", "username": "private-handle",
                   "url": "https://github.com/map-sample", "aliases": ["https://www.github.com/map-sample"],
                   "visibility": "private", "review": "approved",
                   "source_refs": self.phone["source_refs"]}
        self.person["profiles"] = [profile]
        self.save()
        self.select("role_01", "profile", "number", "email_01")
        views = feed.responses(self.run_render(preview=True, write=True))
        display = decode(views["/"])
        self.assertEqual(display["contact"], {"email": "alex@example.invalid"})
        self.assertEqual(display["profiles"], {"github": {"network": "GitHub", "url": profile["url"]}})
        self.assertNotIn("certifications", display)
        for route, body in views.items():
            for hidden in (self.phone["value"], profile["username"], *profile["aliases"]):
                self.assertNotIn(hidden, body.decode())
            if route in ("/resume.json", "/experience.json"):
                self.assertNotIn("alex@example.invalid", body.decode())
                self.assertNotIn(profile["url"], body.decode())
        public = decode(feed.responses(self.run_render(write=True))["/"])
        self.assertEqual(public["contact"], {})
        self.assertEqual(public["profiles"], {})

    def test_context_only_for_visible_records(self):
        skill = self.person["skills"][0]
        del skill["since"]
        skill["years_experience"] = 6
        self.save()
        for show in (True, False):
            ids = ["role_01", "expertise_01", "map_design"]
            if show:
                ids.append("project_01")
            self.select(*ids)
            path = self.state / "selection.json"
            grant = decode(path.read_bytes())
            grant["expertise_examples"] = {"expertise_01": {"record": "project_01",
                                                             "text": "Designed a transfer guide."}}
            path.write_bytes(encode(grant))
            display = decode(feed.responses(self.run_render(preview=True, write=True))["/"])
            item = display["skills"]["map-design"]
            self.assertEqual(item, {"name": "Map design", "category": "Travel"})
            self.assertEqual("projects" in display, show)
            self.assertEqual(display["expertise"]["transit-cartography"].get("example"),
                             "Designed a transfer guide." if show else None)
            self.assertTrue({"id", "confidence_level", "last_used", "skill_training"}.isdisjoint(item))

    def test_project_lifecycle_is_distinct_from_review(self):
        self.select("role_01", "project_01")
        project = self.person["projects"][0]
        for status in (None, "in_development", "complete"):
            if status:
                project["status"] = status
            self.save()
            self.select("role_01", "project_01")
            display = decode(feed.responses(self.run_render(preview=True, write=True))["/"])
            record = display["projects"]["bus-transfer-guide"]
            self.assertEqual(record["title"], project["name"])
            self.assertEqual(record["type"], "project")
            self.assertEqual(record.get("status"), "active" if status == "in_development" else status)
            self.assertFalse({"paths", "health", "visibility", "id", "review"} & record.keys())

    def test_detect_drift_and_refuse_local_edits(self):
        path = self.run_render(write=True)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        for write in (False, True):
            with self.assertRaises(ValueError):
                self.run_render(write=write)
        path.write_bytes(original)
        (path.parent / "current.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.run_render()
        (self.state / "catalog.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.run_render(write=True)

    def test_unsafe_prose_never_reaches_disk(self):
        for value in ("Alex Example", "555/555/0102", "alex@example.invalid", "role_01"):
            self.person["work_experience"][0]["summary"] = "Contact " + value
            self.save()
            with self.assertRaises(ValueError):
                self.run_render(write=True)
            self.assertFalse((self.state / "website").exists())

    def test_catalog_term_can_also_be_its_own_display_label(self):
        self.person["skills"].append({**self.person["skills"][0], "id": "html5",
                                      "facet_name": "HTML5", "visibility": "public"})
        self.person["work_experience"][0]["summary"] = "Designed HTML5 maps."
        catalog = decode((self.state / "catalog.json").read_bytes())
        catalog["groups"][0]["subgroups"][0]["facets"][0]["facet_id"] = "html5"
        display = decode(derive.website(self.person, catalog, decode(self.recipe.read_bytes())))
        self.assertEqual(display["skills"][0]["name"], "HTML5")

    def test_reviewed_editorial_choices_do_not_authorize_private_records(self):
        self.select("role_01", "gain_01", "expertise_01", "map_design")
        path = self.state / "selection.json"
        grant = decode(path.read_bytes())
        grant["achievement_topics"] = {"gain_01": "route-maps"}
        grant["expertise_examples"] = {"expertise_01": {"record": "role_01", "text": "Mapped routes."}}
        path.write_bytes(encode(grant))
        reviewed = self.run_render(preview=True, write=True).read_bytes()
        pin = derive.digest(reviewed)
        # Skills and expertise are still ineligible for production.
        with self.assertRaisesRegex(ValueError, "reviewed"):
            self.run_render(write=True, reviewed_sha256=pin)
        self.assertFalse((self.state / "website").exists())
        for section in ("skills", "expertise"):
            self.person[section][0]["visibility"] = "public"
        self.person["revision"] += 1
        self.save()
        with self.assertRaisesRegex(ValueError, "revision"):
            self.run_render(write=True, reviewed_sha256=pin)
        grant["source_sha256"] = derive.digest(self.source.read_bytes())
        path.write_bytes(encode(grant))
        prod = self.run_render(write=True, reviewed_sha256=pin)
        self.assertEqual(prod.read_bytes(), reviewed)
        self.assertEqual(self.run_render(reviewed_sha256=pin), prod)
        with self.assertRaisesRegex(ValueError, "reviewed"):
            self.run_render(write=True)
        self.assertEqual(self.run_render(reviewed_sha256=pin), prod)
        grant["achievement_topics"]["gain_01"] = "changed"
        path.write_bytes(encode(grant))
        with self.assertRaisesRegex(ValueError, "reviewed"):
            self.run_render(write=True, reviewed_sha256=pin)
        self.assertEqual(prod.read_bytes(), reviewed)
