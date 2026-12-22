# Work record updates

Use Resume Machine’s `data/source/resume.source.json` work array for professional roles and titles. Application Helper’s approved work records supply names and precise dates. The public summaries and highlights were edited for clarity using career material and the previous public CV.

1. Compare the roles with the approved `work_experience.entries` section or the earlier `profile.typed_facts.work_experience` list. Select only the fields already present in [experience.json](../../experience.json). Keep identifiers stable and order roles newest first.
2. Review the text for public release. Keep contact information, files, raw evidence, aliases and provenance outside the repository. The build rejects unexpected fields, including fields inside dates. It cannot decide whether prose is safe to publish.
3. Run the tests and build in the [README](../../README.md). Validate the work section against Application Helper’s `schemas/data-work-experience.schema.json` when changing its structure. Check the generated `work` array against [JSON Resume v1.0.0](https://github.com/jsonresume/resume-schema/blob/v1.0.0/schema.json).
4. Review both responses locally before publishing. No live private source is read during a build or HTTP request.
