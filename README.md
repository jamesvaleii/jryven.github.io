# jamesvaleii.com

The first release serves work experience as JSON. A future portfolio can render the same data and keep both named endpoints stable.

| Path | Response |
| --- | --- |
| `/` | Same JSON body as `/experience.json` during the API-only release |
| `/experience.json` | Application Helper `application-helper.data.work-experience/v1` with ordered `entries` |
| `/resume.json` | Resume Machine’s [JSON Resume](https://github.com/jsonresume/resume-schema/blob/v1.0.0/schema.json) work section, keyed by `work` |

[experience.json](experience.json) is the only editable public data file. It contains three work records shared by both sources. [Data and release notes](documentation/README.md) describe how to update it.

## Preview

Use Python 3.10 or later. No external packages or private inputs are needed.

```sh
python3 -m unittest -v
python3 feed.py serve --port 8000
```

Read [the local feed](http://127.0.0.1:8000/) or run `curl -i http://127.0.0.1:8000/resume.json`. Restart the preview after editing the data. It serves only the three routes in the table.

## Publish

`python3 feed.py build` creates the `_site/` artifact. GitHub Pages must use **GitHub Actions** as its source before this version reaches main. The previous branch-based publisher served the repository root. The [workflow](.github/workflows/static.yml) tests pull requests and deploys only the built artifact from main.

On GitHub Pages, use `/experience.json` for API clients. Pages serves the root JSON body through `index.html` with a `text/html` header. For strict JSON at the root, configure a host to serve `/experience.json` internally for `/` with `Content-Type: application/json`. The local preview uses this behavior. See [GitHub Pages MIME types](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site#mime-types-on-github-pages).
