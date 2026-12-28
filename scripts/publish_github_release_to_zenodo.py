"""publish_github_release_to_zenodo.py

Creates a new version of the FRIDA Common Dictionary record on Zenodo from a GitHub release.

Usage (run from the repository root; the GitHub workflow does this):
    python3 scripts/publish_github_release_to_zenodo.py --tag v1.1 --assets-dir release_assets [--dry-run]

Environment:
    ZENODO_TOKEN  Zenodo personal access token with scopes deposit:write and deposit:actions.

Settings are read from config/zenodo_release.json (path relative to the repository root):
    zenodo_api_url                     API base, https://zenodo.org/api
    zenodo_record_id                   any published version of the record; the latest one is looked up
    repository_files                   files of the repository uploaded with every version (e.g. frida.ttl)
    required_release_asset_extensions  extensions that must be among the release assets (e.g. .pdf)
    version_tag_prefix                 prefix removed from the tag to get the version (v1.1 -> 1.1)
    auto_publish                       true: publish the new version; false: leave it as a draft to check on Zenodo

Steps (Zenodo deposit API, https://developers.zenodo.org/):
    1 find the latest published version
    2 check that the token can open it; stop if that version number is already on Zenodo (dry run stops after
      listing the files)
    3 create the new version draft (actions/newversion)
    4 remove the files copied from the previous version, upload the release assets and repository files
    5 set version and publication date, drop the previous DOI so Zenodo registers a new one
    6 publish, if auto_publish is true
Only the Python standard library is used."""
import argparse
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_CONFIG_PATH = os.path.join(REPOSITORY_ROOT, 'config', 'zenodo_release.json')
USER_AGENT = 'frida-common-dictionary-release/1.0 (+https://github.com/frida-msca/common-dictionary)'


def call_zenodo_api(method, url, token, json_body=None, raw_body=None):
    """Sends one request to the Zenodo API and returns (status, parsed JSON or None). Raises on HTTP errors."""
    headers = {'User-Agent': USER_AGENT, 'Accept': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    data = None
    if json_body is not None:
        data = json.dumps(json_body).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    elif raw_body is not None:
        data = raw_body
        headers['Content-Type'] = 'application/octet-stream'
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            body = response.read()
            return response.status, (json.loads(body) if body.strip() else None)
    except urllib.error.HTTPError as error:
        detail = error.read().decode('utf-8', 'replace')[:2000]
        raise SystemExit(f'Zenodo API error {error.code} on {method} {url}\n{detail}')


def version_from_tag(tag, prefix):
    """Turns a release tag into a version number: 'v1.1' -> '1.1'."""
    return tag[len(prefix):] if prefix and tag.startswith(prefix) else tag


def list_files_to_upload(assets_dir, repository_files, required_extensions):
    """Returns [(file name on Zenodo, local path)]: every release asset, then the repository files."""
    files = []
    if assets_dir and os.path.isdir(assets_dir):
        for name in sorted(os.listdir(assets_dir)):
            path = os.path.join(assets_dir, name)
            if os.path.isfile(path):
                files.append((name, path))
    for extension in required_extensions:
        if not any(name.lower().endswith(extension.lower()) for name, _ in files):
            raise SystemExit(f'No release asset ends with {extension}: attach it to the GitHub release.')
    for relative_path in repository_files:
        path = os.path.join(REPOSITORY_ROOT, relative_path)
        if not os.path.isfile(path):
            raise SystemExit(f'Repository file not found: {relative_path}')
        name = os.path.basename(relative_path)
        if any(existing == name for existing, _ in files):
            raise SystemExit(f'{name} is both a release asset and a repository file: keep only one.')
        files.append((name, path))
    return files


def main():
    parser = argparse.ArgumentParser(description='Publish a GitHub release as a new Zenodo version.')
    parser.add_argument('--tag', required=True, help='release tag, e.g. v1.1')
    parser.add_argument('--assets-dir', default='', help='folder with the downloaded release assets')
    parser.add_argument('--config', default=DEFAULT_CONFIG_PATH, help='settings file')
    parser.add_argument('--dry-run', action='store_true', help='check access and files, change nothing')
    arguments = parser.parse_args()

    with open(arguments.config, encoding='utf-8') as handle:
        config = json.load(handle)
    api = config['zenodo_api_url'].rstrip('/')
    token = os.environ.get('ZENODO_TOKEN', '')
    if not token:
        raise SystemExit('ZENODO_TOKEN is not set (GitHub: Settings > Secrets and variables > Actions).')
    new_version = version_from_tag(arguments.tag, config.get('version_tag_prefix', ''))
    today = datetime.date.today().isoformat()

    # 1 latest published version
    _, latest = call_zenodo_api('GET', f"{api}/records/{config['zenodo_record_id']}/versions/latest", None)
    latest_id = latest['id']
    latest_version = (latest.get('metadata') or {}).get('version', '')
    print(f'Latest published version: {latest_version} (record {latest_id}, DOI {latest.get("doi")})')
    # 2 token check
    call_zenodo_api('GET', f'{api}/deposit/depositions/{latest_id}', token)
    print('Token accepted for this record.')
    if latest_version == new_version:
        print(f'Version {new_version} is already on Zenodo: nothing to do.')
        return

    try:
        files = list_files_to_upload(arguments.assets_dir, config.get('repository_files', []),
                                     config.get('required_release_asset_extensions', []))
    except SystemExit as problem:
        if not arguments.dry_run:
            raise
        print(f'Dry run: {problem}')
        files = []
    print('Files for the new version: ' + (', '.join(name for name, _ in files) or 'none found'))
    if arguments.dry_run:
        print(f'Dry run: version {new_version} would be created with the files above. Nothing changed.')
        return

    # 3 new version draft
    _, response = call_zenodo_api('POST', f'{api}/deposit/depositions/{latest_id}/actions/newversion', token)
    draft_url = response['links']['latest_draft']
    _, draft = call_zenodo_api('GET', draft_url, token)
    draft_id = draft['id']
    print(f'Draft created: {draft_id}')

    # 4 files
    for existing in draft.get('files') or []:
        call_zenodo_api('DELETE', existing['links']['self'], token)
        print(f"Removed file copied from the previous version: {existing.get('filename')}")
    bucket = draft['links']['bucket']
    for name, path in files:
        with open(path, 'rb') as handle:
            call_zenodo_api('PUT', f'{bucket}/{urllib.parse.quote(name)}', token, raw_body=handle.read())
        print(f'Uploaded {name} ({os.path.getsize(path)} bytes)')

    # 5 metadata
    metadata = dict(draft['metadata'])
    metadata.pop('doi', None)
    metadata.pop('prereserve_doi', None)
    metadata['version'] = new_version
    metadata['publication_date'] = today
    call_zenodo_api('PUT', f'{api}/deposit/depositions/{draft_id}', token, json_body={'metadata': metadata})
    print(f'Metadata set: version {new_version}, publication date {today}')

    # 6 publish
    if not config.get('auto_publish', False):
        print(f'auto_publish is false: check and publish the draft at https://zenodo.org/uploads/{draft_id}')
        return
    _, published = call_zenodo_api('POST', f'{api}/deposit/depositions/{draft_id}/actions/publish', token)
    print(f"Published version {new_version}: DOI {published.get('doi')}, concept DOI {config.get('concept_doi')}")


if __name__ == '__main__':
    sys.exit(main())
