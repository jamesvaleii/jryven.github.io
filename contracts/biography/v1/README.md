# Biography v1

**Draft for review.** [Schema](biography.schema.json) · [Fictional biography](example.json) · [Reference reader](biography.py) · [Glossary](../../../GLOSSARY.md)

One private document holds the accepted facts about one person. Its consumers read the same revision and generate their own formats. This repository contains the proposed contract and fictional test data. Keep the real document, source snapshots, evidence, exports and application attachments outside this public repository.

## What one change means

In the [example](example.json), `role_01` is public and `role_02` is professional. Both achievements associated with the first role have verified evidence. Only one has been approved for public release.

| Reader | What it gets from that revision |
| --- | --- |
| Website | One role with the public identifier `example-studio` and one highlight. No internal identifiers, contact information, source locations or raw claims. |
| Resume Machine | Two jobs and two highlights for the first role. The current job starts in 2024, with no invented month or end date. |
| Application Hellper | Two work entries, stable internal IDs, dates with precision and explicit employment flags. It retains control of attachment verification, destination approval and execution. |

Correcting a date in `work_experience` updates eligible views the next time they are generated. The [website renderer](../../../derive.py) creates a separate presentation for the domain. The `website` adapter in this module is the compatibility work section. The private [rendering workflow](../../../documentation/development/abstract.md) also describes the cover-letter phone reader and the local preview.

## Ownership and versioning

- **One writer.** A private editing process accepts corrections into the biography. During migration, edits in the existing projects become proposed corrections. After cutover, generated copies are read-only. The shared format can travel independently of the website.
- **One revision per accepted edit.** Keep the identity ID stable. Increment `revision` for every accepted change and record the source revision and digest in each private build receipt. A writer should reject edits against a stale revision. Those operations belong to the future writer.
- **One contract version.** `schema_version` is exactly `biography/v1`. This draft uses closed objects. Coordinate schema changes across readers before switching writers. Incompatible shapes or meanings require a new major version and an explicit migration.
- **Separate approvals.** Verification concerns a claim. Review concerns the wording and chosen audience. A record marked `approved` needs a source reference. A change to facts, wording, evidence or audience should return it to draft for review. Schema validation cannot authenticate a reviewer or grant permission to publish, apply or upload.

## Record model

Only the version, revision and identity are mandatory. Missing optional collections contribute no records. Empty lists express a reviewed or imported list with zero items. Keep records in intended display order. Do not match by array position.

| Canonical records | Existing material and mapping |
| --- | --- |
| `identity`, `contact`, `profiles` | Resume Machine `basics` and approved applicant facts. The résumé view uses approved primary contacts and canonical profile URLs. Keep alternate URLs in `aliases` for matching within the private biography. |
| `narratives` | Store biography, professional summary, career summary, professional profile, values, current focus and goals as individually reviewed texts. Use `variant`, `locale` and `as_of` for different lengths, languages and dates. Preserve the intended purpose of existing narratives. |
| `work_experience` | One record per employer, position and period. Retain an existing private UID as `id` where unique. Map public roles to stable `public_slug` values. Map company/title to résumé `name`/`position` and helper `company`/`job_title`. |
| `volunteer_experience`, `education`, `certifications`, `languages` | Map to résumé `volunteer`, `education`, `certificates` and `languages`. Keep degree name, degree type and field separate. Omit unknown school dates. |
| `skills`, `expertise`, `interests` | Reuse existing facet IDs. Resume Machine supplies the default catalog. A personal skill may refine `facet_name` and `facet_type`, and record `years_experience` independently of `since` and `last_used`. Keep proficiency, confidence, training and index placement with the personal skill. Map “Core Expertise” to expertise. Reserve interests for personal interests. |
| `projects`, `achievements` | Link roles, skills and results by ID. Reuse a result in a job and a project by linking the same achievement. Optional project `status` tracks development independently of editorial `review`. Include relevant status in the description for résumé readers that lack this field. Case studies can preserve context, problem, action and impact. |
| `publications`, `awards` | Preserve the existing collections when there are records to represent. |
| `claims`, `sources` | Private supporting material. Preserve evidence IDs, authority, verification state, parent claims, notes and source locators. A source reference can name the fields it supports, such as dates supplied by an approved correction. |

### Rules across records

Apply **both** the Draft 2020-12 schema and `validate(document)` in [biography.py](biography.py). A port to another language must enforce the same cross-record rules.

1. Use globally unique IDs. Resolve each link to its expected collection. Public slugs are unique and independent of private IDs. Identify sources by stable references pinned to a revision or digest.
2. Dates have year, month or day precision. Do not pad. For employment, an explicit null end means ongoing. An omitted end means unknown, which blocks approval. Reject impossible dates and ranges reversed at their common precision.
3. A claim supporting approved content must be a candidate fact with status `verified`, `operator_verified` or `verified_qualitative`. Check parent claims too. Reject cycles. Restrictions and preferences cannot substantiate an achievement.
4. `draft` and `withdrawn` records are ineligible. `private` records stay internal. The professional views can use approved professional and public records. The website can use only approved public records. Check linked achievements independently. The compatibility work feed exports exactly eight work fields. An empty public work selection stops derivation.
5. Allow multiple roles at one employer. Application Hellper currently matches by employer or alias. Its reference export rejects ambiguous matches pending an ID-aware reader. Preserve the roles separately.
6. A catalog term alone cannot establish a personal skill. Resolve each projected skill to exactly one catalog facet. The personal index keeps its own ordering and may revisit a subgroup later.

## Running the draft

Use Python 3.10+ with `jsonschema` 4.26.0. Run from the repository root.

```sh
python3 -m unittest discover -s contracts/biography/v1 -v
```

The following preview reads only the fictional file. Run from this directory.

```python
import json
from pathlib import Path
from biography import project

person = json.loads(Path("example.json").read_text(encoding="utf-8"))
public_work = project(person, "website")
applicant_work = project(person, "application-helper")
candidate_sections = project(person, "resume-machine")
print(json.dumps(public_work, indent=2))
```

For a full personal skills view, pass the existing grouped catalog as `catalog=` to the Resume Machine projection. Without a catalog the reader omits the skills section. Pair `skill_index(person, catalog)` with `skill_catalog(person, catalog)` for the existing adapter. Both include only approved professional or public personal decisions. To introduce a distinct term missing from the catalog, set `catalog_extension` to true and supply its name, type and placement in an existing subgroup. The reader applies these changes to a copy and removes matching synonyms that would misidentify the new term. Reported durations stay in the biography where the consumer lacks a duration field.

For an offline integration check, use Application Hellper’s Python environment and a local copy of the [JSON Resume 1.0.0 schema](https://github.com/jsonresume/resume-schema/blob/v1.0.0/schema.json). The final flag is optional.

```sh
"$HELPER/.venv/bin/python" -B contracts/biography/v1/check_consumers.py \
  --helper "$HELPER" --resume-schema "$JSON_RESUME_SCHEMA"
```

The check validates the website response and its public JSON Resume view, runs the real helper's Resume Machine adapter against a synthetic capture, and composes and reads back a fictional applicant work section. It does not execute the full Resume Machine generator, submit an application or deploy the feed.

## Adoption checklist

1. **Reconcile the input.** Verify the source revision and digest before importing a résumé snapshot. Retain the capture and approved corrections in private storage.
2. **Review conflicts.** Keep approved applicant dates and names as the initial candidates. Fill missing titles or summaries from matched résumé records. Resolve differences in dates and education before accepting a revision. Do not silently truncate narratives to application form limits. Preserve personal skill placements using `index_placement`.
3. **Maintain the private master.** Import changes in draft state, with field-level provenance for merged records. Review old highlights individually and link verified results. Keep raw evidence, eligibility, PDF paths, approvals and per-job state in their existing protected systems. Store only the supporting claims and references needed by the biography.
4. **Compare in parallel.** Validate a single revision and compare the three generated views to their current inputs. Exercise the full résumé generator and application composition with test data. The helper projection is its standalone work section. Its protected core, attachment digest, eligibility and destination approvals still come from the helper.
5. **Cut over once.** Retire hand edits to generated records only after parity and review. Feed the existing website build a reviewed public projection from a private build step. Keep the full biography out of the checkout, artifacts and logs. Retain the previous known-good revision for rollback.
