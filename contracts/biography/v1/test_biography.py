"""Run from the project root with python3 -m unittest discover -s contracts/biography/v1."""

import json
from copy import deepcopy
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator, ValidationError

from biography import SCHEMA, project, skill_catalog, skill_index, validate


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(Path(__file__).with_name("example.json").read_text(encoding="utf-8"))
        self.role, self.other = self.doc["work_experience"]
        self.claim = self.doc["claims"][0]

    def test_contract_and_minimum(self):
        Draft202012Validator.check_schema(SCHEMA)
        validate(self.doc)
        validate({"schema_version": "biography/v1", "revision": 1,
                  "identity": {"id": "p", "name": "Example", "visibility": "private", "review": "draft"}})

    def test_consumer_boundaries(self):
        self.role.update(operator_alias="Internal only", location="Private location")
        output = project(self.doc, "website")
        self.assertEqual(len(output["entries"]), 1)
        entry = output["entries"][0]
        self.assertEqual(set(entry), {"company", "job_title", "summary", "entry_id", "highlights",
                                      "start", "end", "currently_employed"})
        self.assertEqual(entry["entry_id"], "example-studio")
        self.assertEqual(entry["highlights"], [self.doc["achievements"][0]["text"]])
        for text in ("Internal only", "Private location", "role_01", "source_01", "example.invalid",
                     self.other["company"], self.claim["text"], self.doc["achievements"][1]["text"]):
            self.assertNotIn(text, json.dumps(output))
        helper = project(self.doc, "application-helper")["entries"]
        self.assertEqual([row["entry_id"] for row in helper], ["role_01", "role_02"])
        self.assertEqual([row["currently_employed"] for row in helper], [False, True])
        resume = project(self.doc, "resume-machine")
        self.assertEqual(len(resume["work"][0]["highlights"]), 2)
        self.assertEqual(resume["work"][0]["endDate"], "2023-11")
        self.assertEqual(resume["work"][1]["startDate"], "2024")
        self.assertNotIn("endDate", resume["work"][1])
        self.assertNotIn("startDate", resume["education"][0])
        self.assertEqual(resume["projects"][0]["highlights"], entry["highlights"])

    def test_project_status_is_independent_of_review(self):
        item = self.doc["projects"][0]
        item.update(status="in_development", description="A transit guide in development.")
        result = project(self.doc, "resume-machine")["projects"][0]
        self.assertEqual(result["description"], item["description"])
        self.assertNotIn("status", result)
        item["review"] = "draft"
        self.assertEqual(project(self.doc, "resume-machine")["projects"], [])
        item["status"] = ""
        with self.assertRaises(ValidationError):
            validate(self.doc)

    def test_closed_objects_and_provenance(self):
        for field, value in (("currently_employed", True), ("source_refs", []), ("end", {}),
                             ("public_slug", "Role_ABC"), ("summary", "<b>Markup</b>")):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                self.role[field] = value
                validate(self.doc)
            self.setUp()
        self.role["source_refs"][0]["fields"] = ["job_title", "typo"]
        with self.assertRaisesRegex(ValueError, "absent field"):
            validate(self.doc)

    def test_unknown_dates_are_distinct_from_current(self):
        del self.other["end"]
        with self.assertRaises(ValidationError):
            validate(self.doc)
        self.other["review"] = "draft"
        self.assertEqual(len(project(self.doc, "application-helper")["entries"]), 1)

    def test_dates(self):
        for bad in ({"precision": "year", "year": 2023, "month": 2},
                    {"precision": "day", "year": 2023, "month": 2, "day": 29},
                    {"precision": "month", "year": 2023, "month": 13},
                    {"precision": "year", "year": 2019}):
            with self.subTest(end=bad), self.assertRaises((ValueError, ValidationError)):
                self.role["end"] = bad
                validate(self.doc)
        self.role["end"] = {"precision": "day", "year": 2024, "month": 2, "day": 29}
        self.assertEqual(project(self.doc, "resume-machine")["work"][0]["endDate"], "2024-02-29")

    def test_duplicate_or_mistyped_references(self):
        for field, value in (("id", "person_01"), ("skill_ids", ["gain_01"]),
                             ("achievement_ids", ["unknown"]), ("claim_ids", ["source_01"])):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.role[field] = value
                validate(self.doc)
            self.setUp()
        self.other["public_slug"] = self.role["public_slug"]
        with self.assertRaisesRegex(ValueError, "slug"):
            validate(self.doc)

    def test_job_slug_cannot_reuse_another_records_private_id(self):
        self.doc["identity"]["id"] = self.role["public_slug"]
        with self.assertRaisesRegex(ValueError, "slug"):
            project(self.doc, "website")

    def test_eligibility_and_publication_are_separate(self):
        self.doc["achievements"][0]["review"] = "withdrawn"
        self.assertEqual(project(self.doc, "website")["entries"][0]["highlights"], [])
        self.role["visibility"] = "private"
        with self.assertRaisesRegex(ValueError, "No approved public"):
            project(self.doc, "website")
        self.assertEqual(len(project(self.doc, "resume-machine")["work"]), 1)

    def test_pending_restricted_and_cyclic_claims(self):
        self.claim["verification_status"] = "pending_operator_confirmation"
        with self.assertRaisesRegex(ValueError, "eligible"):
            validate(self.doc)
        self.claim.update(verification_status="verified", authority="restriction", evidence_type="restriction")
        with self.assertRaisesRegex(ValueError, "eligible"):
            validate(self.doc)
        self.claim.update(authority="candidate_fact", evidence_type="outcome", extends=["claim_01"])
        with self.assertRaises(ValueError):
            validate(self.doc)

    def test_repeated_employer_is_only_ambiguous_for_helper(self):
        self.other["operator_alias"] = self.role["company"].upper()
        self.assertEqual(len(project(self.doc, "resume-machine")["work"]), 2)
        with self.assertRaisesRegex(ValueError, "disambiguate"):
            project(self.doc, "application-helper")

    def test_profile_aliases_are_unique_and_private(self):
        profile = dict(id="profile", network="Example", url="https://example.org/me",
                       aliases=["https://example.org/old"], review="approved",
                       visibility="professional", source_refs=self.doc["skills"][0]["source_refs"])
        self.doc["profiles"] = [profile]
        output = project(self.doc, "resume-machine")
        self.assertEqual(output["basics"]["profiles"], [{"network": "Example", "url": profile["url"]}])
        self.assertNotIn("/old", json.dumps(output))
        profile["aliases"].append(profile["url"])
        with self.assertRaisesRegex(ValueError, "Duplicate profile"):
            validate(self.doc)
        profile["aliases"] = ["ftp://example.org/old"]
        with self.assertRaises(ValidationError):
            validate(self.doc)

    def test_vocabulary_decisions_are_scoped_to_approved_skills(self):
        catalog = {"groups": [{"group_id": "g", "group_name": "Maps", "subgroups": [
            {"subgroup_id": "s", "facets": [{"facet_id": "map_design", "facet_name": "Maps",
                                             "synonyms": ["GIS", "cartography"]}]}]}]}
        original = deepcopy(catalog)
        skill = self.doc["skills"][0]
        skill.update(facet_name="Map design", facet_type="skill", years_experience=4)
        extension = dict(deepcopy(skill), id="gis", facet_name="GIS", catalog_extension=True,
                         index_placement={"group_id": "g", "subgroup_id": "s"})
        self.doc["skills"].append(extension)
        resolved = skill_catalog(self.doc, catalog)["groups"][0]["subgroups"][0]["facets"]
        self.assertEqual(resolved[0]["synonyms"], ["cartography"])
        self.assertEqual(resolved[1]["facet_id"], "gis")
        self.assertEqual(resolved[0]["facet_type"], "skill")
        output = project(self.doc, "resume-machine", catalog=catalog)
        self.assertEqual(output["skills"][0]["keywords"], ["Map design", "GIS"])
        self.assertEqual(catalog, original)
        extension["visibility"] = "private"
        skill["review"] = "draft"
        self.assertEqual(skill_catalog(self.doc, catalog), original)
        del extension["facet_type"]
        with self.assertRaises(ValidationError):
            validate(self.doc)

    def test_skill_catalog_does_not_confer_personal_ability(self):
        catalog = {"groups": [{"group_id": "g", "group_name": "Maps", "subgroups": [
            {"subgroup_id": "s", "facets": [{"facet_id": key, "facet_name": key.upper()}
                                            for key in ("map_design", "gis", "surveying", "other")]}]}]}
        original = self.doc["skills"][0]
        self.doc["skills"] += [dict(deepcopy(original), id="gis", index_placement={
            "group_id": "g", "subgroup_id": "legacy"}), dict(deepcopy(original), id="surveying")]
        index = skill_index(self.doc, catalog)
        self.assertEqual([s["subgroup_id"] for s in index["groups"][0]["subgroups"]], ["s", "legacy", "s"])
        resume = project(self.doc, "resume-machine", catalog=catalog)
        self.assertEqual(resume["skills"][0]["keywords"], ["MAP_DESIGN", "GIS", "SURVEYING"])
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            skill_index(self.doc, {"groups": []})


if __name__ == "__main__":
    unittest.main()
