# Release checks

- Select GitHub Actions as the Pages publishing source.
- Follow the [private rendering workflow](abstract.md#private-preview-and-production). Compare the checkout's `site.json` with the verified production output. Keep private previews and receipts outside version control.
- Run `python3 -B -m unittest discover -s contracts/biography/v1` with the [contract dependencies](../../contracts/biography/v1/README.md#running-the-draft). The public CI job runs only the root test suite.
- Run `python3 -B -m unittest` and `python3 -B feed.py build` from a clean copy of the release files. Confirm the build contains only `CNAME`, `index.html`, `cv/index.html`, `biography.json`, `experience.json` and `resume.json` under `_site/`.
- Check both domains over HTTPS. Follow redirects from `/` and `/cv` and compare the HTML with the built pages. Check navigation, JSON controls and print previews on both pages. Review the print text separately from the embedded JSON.
- Compare all three named feeds with the build and confirm each returns `application/json`.
- Confirm that private files, review annotations and repository files are absent from the published site.
- To roll back, redeploy the previous known-good Pages artifact or restore the prior site revision and its publishing source.
