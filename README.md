# jamesvaleii.com

The site presents selected professional information as JSON. A future design can render the same responses.

| Path | Response |
| --- | --- |
| `/` and `/biography.json` | Professional biography with [named collections](documentation/user/guide.md) such as `skills["node-js"]` |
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

Read [the local biography](http://127.0.0.1:8000/biography.json). Restart the preview after replacing the snapshot. The server exposes only the four paths in the table.

## Publication

The [workflow](.github/workflows/static.yml) tests pull requests and deploys only the five files built under `_site/` from main. Select GitHub Actions as the Pages source before release. Review the [release checks](documentation/development/roadmap.md).

Use `/biography.json` for API clients. GitHub Pages serves the same bytes through `index.html` at the root with a `text/html` header. A host with header control can serve the root as `application/json`, as the local preview does.
