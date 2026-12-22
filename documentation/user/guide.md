# Read the feed

Use `GET /experience.json` to read the Application Helper work section. Iterate over `entries` in display order. Each job has a stable `entry_id`, `company`, `job_title`, `start`, `end`, `currently_employed`, `summary` and plain-text `highlights`. Dates carry a numeric year and, where known, month and day. The `precision` field indicates which parts are known. An ongoing job has a null end date.

Use `GET /resume.json` to consume the same experience as a JSON Resume `work` array. The projection maps company to `name`, title to `position` and dates to `startDate` and `endDate` in ISO format. Current jobs omit `endDate`. The summaries and highlights are identical in both formats.

These are public work sections. A full Application Helper source also needs private applicant details and an attachment binding. Keep those separate.
