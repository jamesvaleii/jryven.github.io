# jamesvaleii.com

The biography and CV offer an interactive JSON view and a printable layout. API clients should use the named JSON feeds.

| Path | Response |
| --- | --- |
| `/` | Full professional biography in HTML |
| `/cv/` | Printable CV with projects and expertise omitted from the JSON view |
| `/biography.json` | Professional biography with [named collections](documentation/user/guide.md) such as `skills["node-js"]` |
| `/experience.json` | Application Helper work experience with ordered `entries` |
| `/resume.json` | [JSON Resume](https://github.com/jsonresume/resume-schema/blob/v1.0.0/schema.json) work section |

[site.json](site.json) is a filtered snapshot for release. Keep the private biography, record selection and receipts outside this repository. Correct facts at their origin and regenerate the snapshot using the [private rendering workflow](documentation/development/abstract.md).

## Preview the release snapshot

Use Python 3.10 or later. The public build uses only the standard library.

```sh
python3 -m unittest -v
python3 feed.py build
python3 feed.py serve --port 8000
```

Open the [biography](http://127.0.0.1:8000/) or [CV](http://127.0.0.1:8000/cv/). The [standalone pages](preview/) also work offline. When the snapshot changes, update both pages and review the print layouts. The build checks the embedded JSON against the public data. Restart the preview to load changes.

## Publication

The [workflow](.github/workflows/static.yml) tests pull requests and deploys only the six files built under `_site/` from main. Select GitHub Actions as the Pages source before release. Review the [release checks](documentation/development/roadmap.md).
