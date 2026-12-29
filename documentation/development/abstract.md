# Generate and verify a filtered snapshot

## Private source

The canonical document is `~/.config/platform/operator/bio.json` on linuxNode. The protected settings validator checks its location, permissions and basic structure. The private renderer applies the [full biography contract](../../contracts/biography/v1/README.md) and checks the Resume Machine vocabulary against its recorded digest. Corrections go into a new protected revision. Keep the Mac import as a historical copy. Never put the biography into Git, shared reference outputs, general platform sync, Pages, build logs or browser responses.

The phone stays in its approved primary private contact record. A local cover-letter template can use the dedicated reader in the private renderer environment with Python and `jsonschema` installed.

```python
from contracts.biography.v1.biography import cover_letter_phone

template_context["phone"] = cover_letter_phone()
```

The reader fails if the file is unsafe or the primary approved private number is ambiguous or unavailable. Use the return value only for the intended private document.

## Which records can appear

[The recipe](../../contracts/biography/v1/website.json) selects the source, vocabulary, allowed networks and narrative types. The [presentation rules](../../presentation.py) enumerate fields independently for each section. The renderer creates new objects and checks linked achievements independently.

| Section | Selection |
| --- | --- |
| Identity, contact, profiles | Professional title, one eligible primary email and canonical GitHub and LinkedIn URLs. Keep phone, address, profile aliases and separate usernames private. |
| Narratives | Selected career summary text |
| Employment, volunteering, education, certifications | Organizations, positions or credentials, dates and selected descriptions. Hide certifications when empty. Omit locations, links, aliases and scores. |
| Skills | Catalog name, category and an optional recorded start year. Omit proficiency, durations, projects, confidence, training, internal IDs and last-use dates. |
| Expertise | Area name and linked skills visible in this view. Preview examples summarize selected work, achievements or projects. |
| Projects, achievements, publications, awards, interests | Include only populated sections. Display job results with the employer. |
| Languages, claims, sources | Always omit |

No response includes editorial state, evidence, source references or private IDs. Only the biography has dedicated email and profile URL fields. The renderer checks prose against known identity and contact values. The public build validates the snapshot again and rejects unexpected fields, markup and common contact patterns outside the dedicated fields. Review the wording before release.

## Named collections and projects

Only the website presentation converts collections to objects keyed by descriptive slugs. Duplicate, empty and purely numeric keys stop generation. A skill's label and its references in expertise use the same key. The work feeds retain their ordered arrays, date objects or ISO strings, and highlight text. Each job's snapshot stores highlights by topic so the website can prefix each topic with the public job slug. The private selection can supply `achievement_topics` keyed by achievement ID. A short phrase derived from the text is the fallback.

The project projection follows the lifecycle vocabulary in Voyante's `policies/planning/project-records.md` and `policies/logging/schemas/project-registry.schema.json`. Each public key comes from the title. A portfolio entry has type `project`. The biography's application or case study classification becomes `format`. An explicit `in_development` state maps to `active`. Missing states remain absent. The renderer reads no live registry records and exports no operational paths, aliases, health, plans or internal IDs.

## Private preview and production

Run from the installed renderer directory `~/.local/lib/platform/biography` on linuxNode. The platform state directory is `~/.local/state/platform/biography`. Its private `selection.json` contains `source_sha256` for the exact input bytes and a `records` array of selected IDs. The preview may include selected, approved private records. Changing the source invalidates that selection. A preview does not change visibility or grant release permission.

```sh
python3 -B derive.py --preview --write
python3 -B derive.py --preview
```

The selection can include `expertise_examples`, keyed by expertise ID. Each example pairs its display `text` with a supporting `record` ID. Both the area and supporting record must be selected. These editorial examples remain in the preview until release review.

The first command writes `preview/site.json` and `preview/current.json` in private state. The second regenerates them in memory and verifies both. Following the Voyante derivation pattern, the receipt records source revision, paths, input hashes, recipe and renderer hashes, audience, target, byte count and output hash. A changed output that disagrees with the prior receipt blocks replacement. Keep receipts private.

For a Mac preview, transfer only the filtered snapshot through the approved private route. From the website checkout, run the following command.

```sh
python3 feed.py serve --port 8111 --preview "$HOME/Library/Application Support/Biography/website-preview/site.json"
```

Production requires approved public records and a public slug for each job. An empty eligible job list stops generation. Review the effect on other consumers before changing visibility in a protected revision. Changing the source invalidates the old selection. Recheck the selection against the new revision before using it.

For a release with curated topics and examples, keep the SHA-256 of the approved `preview/site.json` from its verified private receipt. Set `REVIEWED_SHA256` to that value. Run both commands with the same digest.

```sh
python3 -B derive.py --reviewed-sha256 "${REVIEWED_SHA256:?}" --write
python3 -B derive.py --reviewed-sha256 "${REVIEWED_SHA256:?}"
```

The renderer reads the revision-bound editorial choices and independently selects approved public records. Each example requires a public area and public supporting record. Any byte difference from the reviewed snapshot stops the write. The production receipt records the digest and prevents an ordinary `--write` from replacing a reviewed release. A release without curated choices can omit the digest on first generation.

The production pair uses separate `website/site.json` and `website/current.json` files. Only the verified website snapshot may replace the checkout's `site.json`. Keep the preview and both receipts private. The public build accepts no preview argument.
