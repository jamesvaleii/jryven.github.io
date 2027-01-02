# Read the feeds

Open `/` for the biography or `/cv/` for the CV. Select **JSON** to browse and copy the data. Select **PDF / Print** to read the formatted document, then use the browser’s print dialog to print or save a PDF.

Use `GET /biography.json` for the full public presentation. Read `work_experience` for roles and `achievements` for results. Empty optional sections, including `certifications`, are omitted.

The biography uses named objects throughout. Use `contact.email` for the selected email and `profiles.github.url` for the canonical GitHub link. A narrative is keyed by its purpose. Work experience uses the public job slug. Dates use the known precision, such as `2022-08` for a month or `2021` for a year.

Read a skill by its slug, such as `skills["node-js"]` or `skills.fastapi`. The entry has a display name, category and optional `since` year. Areas of expertise include related skills under the same keys and may include a short example.

Projects use public title slugs, such as `projects["agent-harness"]`. Each entry has a title, type and description. The optional format distinguishes an application from a case study. A missing status means no lifecycle state was provided. The website exposes a subset of Voyante's project fields.

Use `GET /experience.json` to read the Application Helper work section. Iterate over `entries` in display order. Each job has a stable `entry_id`, `company`, `job_title`, `start`, `end`, `currently_employed`, `summary` and plain-text `highlights`. Dates carry a numeric year and, where known, month and day. The `precision` field indicates which parts are known. An ongoing job has a null end date.

Use `GET /resume.json` to consume the same experience as a JSON Resume `work` array. The projection maps company to `name`, title to `position` and dates to `startDate` and `endDate` in ISO format. Current jobs omit `endDate`. The summaries and highlights are identical in both formats.

These are public work sections. A full Application Helper source also needs private applicant details and an attachment binding. Keep those separate.
