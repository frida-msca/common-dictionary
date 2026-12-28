# Publishing a new version on Zenodo

Each GitHub release of this repository becomes a new version of the Zenodo record of the
FRIDA Common Dictionary. All versions share the concept DOI
[10.5281/zenodo.25135079](https://doi.org/10.5281/zenodo.25135079); each version gets its own DOI
(version 1.0: [10.5281/zenodo.25135080](https://doi.org/10.5281/zenodo.25135080)).

## Files

| File | Role |
|---|---|
| `config/zenodo_release.json` | settings: Zenodo record, files to upload, `auto_publish` |
| `scripts/publish_github_release_to_zenodo.py` | creates the Zenodo version (Zenodo deposit API) |
| `.github/workflows/zenodo_release.yml` | runs the script when a release is published |

The repository secret `ZENODO_TOKEN` holds a Zenodo personal access token with the scopes
`deposit:write` and `deposit:actions` (Zenodo > Applications > Personal access tokens).

## Release procedure

1. Update the dictionary and rebuild the PDF (manual step) and `frida.ttl`.
2. Commit `frida.ttl`; the website is rebuilt as before.
3. On GitHub: Releases > Draft a new release. Tag `vX.Y` (e.g. `v1.1`), title "Version X.Y",
   attach the PDF, Publish release.
4. The workflow "Publish release to Zenodo" creates version X.Y on Zenodo with the release assets
   and `frida.ttl`, the version number taken from the tag and today's date as publication date.
   The other metadata (title, creators, contributors, licence, funding, community) are copied
   from the previous version; change them on Zenodo if needed.
5. If `auto_publish` is `false`, open the draft link printed in the workflow log, check it and
   click Publish on Zenodo. With `true`, the version is published at once.

A version number already on Zenodo is skipped, so a release with an old tag changes nothing.

## Checking the setup without changing anything

Actions > Publish release to Zenodo > Run workflow, give `main` or an existing tag, leave "dry_run"
ticked. The log shows the latest Zenodo version, whether the token is accepted and the files that
would be uploaded (with `main` there is no release, so no PDF is found; that is expected).

## Citing

The PDF can print the concept DOI, which is known before a version is created and always leads
to the latest version. The DOI of each version is on its Zenodo page.
