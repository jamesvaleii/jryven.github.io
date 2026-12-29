# Release checks

- Select GitHub Actions as the Pages publishing source.
- Follow the [private rendering workflow](abstract.md#private-preview-and-production). Compare the checkout's `site.json` with the verified production output. Keep private previews and receipts outside version control.
- Run `python3 -B -m unittest discover -s contracts/biography/v1` with the [contract dependencies](../../contracts/biography/v1/README.md#running-the-draft). The public CI job runs only the root test suite.
- Run `python3 -B -m unittest` and `python3 -B feed.py build` from a clean copy of the release files. Confirm the build contains only `CNAME`, `index.html`, `biography.json`, `experience.json` and `resume.json` under `_site/`.
- Verify both domain names over HTTPS. Compare the root body with `/biography.json` and check the media type of each named feed.
- Confirm that the former HTML pages, private files and repository files are absent from the published site.
- To roll back, redeploy the previous known-good Pages artifact or restore the prior site revision and its publishing source.

When a design is ready, render it at `/` using the public data. Keep all three named JSON feeds stable.
