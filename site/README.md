# Bastille Pages

The public GitHub Pages site is the static site in the repository's top-level
`docs/` directory. It includes the home page, release notes, and user and
contributor guides. `site/docs/` keeps the Markdown source for long-form project
notes; link to rendered HTML from the Pages site so readers do not see raw
Markdown.

## Publishing

`.github/workflows/deploy-pages.yml` publishes `docs/` to GitHub Pages when
changes reach `main` and when started manually. In the repository settings,
open **Settings → Pages** and choose **GitHub Actions** as the source.

## Updating release notes

Update `docs/whats-new.html` when preparing a release, and update the latest
release summary on `docs/index.html`. Keep version numbers, dates, and links in
sync with `VERSION`, `CODENAME`, and the matching GitHub Release.
