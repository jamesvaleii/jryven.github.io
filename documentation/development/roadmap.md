# Release checks

Before the first release, select one publisher. The GitHub Pages workflow requires the GitHub Actions publishing source. A host with control over headers can instead map `/` directly to `/experience.json` and serve both as JSON.

- Check that `_site/` contains only `CNAME`, `index.html`, `experience.json` and `resume.json`.
- Verify both domain names over HTTPS. Compare the root response body with `/experience.json` and check the media types on both named feeds.
- Confirm that the former HTML pages and repository files are absent from the published site.
- To roll back, redeploy the previous known-good Pages artifact or restore the prior site revision and its publishing source.

When a design is ready, render it at `/` using the public data. Keep `/experience.json` and `/resume.json` available to existing clients.
