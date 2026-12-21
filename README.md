# iiAXun5026/iiAXun5026.github.io

An APT source for jailbroken iOS, published with Apelin.

Add `https://iiaxun5026.github.io/` in Irisin.

## How it works

- Packages are the `.deb` files in `debs/`, named
  `<Package>_<Version>_<Architecture>.deb`. Apelin's Distribute… page
  publishes a release build here; a `.deb` pushed by hand works the same.
- On every push to `main`, `.github/workflows/update-repository.yml` runs
  `scripts/update-repository.sh`, which indexes `debs/` into `Packages`,
  `Packages.gz`, `Packages.bz2`, `Packages.xz` and `Release`, then renders
  `index.html` from `template.html` + `scripts/render-index.py` (plugin
  list read from the fresh `Packages`, latest version per package) and
  publishes the site to GitHub Pages. Never commit those indexes or `_site/`.
- `template.html` is the fixed page template (card, buttons, styles,
  footer). Only the `<!-- PLUGINS_START -->` … `<!-- PLUGINS_END -->`
  block is generated. Drop a `.deb` into `debs/` and push; the list
  refreshes itself.
- `plugins-meta.json` is optional: map a package id to override its
  `name` / `emoji` / `tag` / `description` shown on the page. Packages
  without an entry get an emoji + tag from their `Section`; if the deb
  (or `depictions/<id>/icon.png`) ships an icon it is extracted to
  `icons/<id>.png` and used instead of the emoji.
- `depictions/<package id>/` holds a package's depiction, icon and
  banner; `sileo-featured.json` the banners Irisin shows at the top of the
  source; `CydiaIcon.png`, when present, the source's icon.

Pages may serve the previous index for up to ten minutes after a push.
