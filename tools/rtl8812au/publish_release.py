"""Check rc1 assets, or publish them using the user's existing GitHub login.

The default operation is a local integrity check. --publish uses Git Credential
Manager only for github.com/Ech35/nekodrop, keeps the credential in memory, and
never prints or writes it. Assets are staged in a draft; publication happens only
after all server digests match the reviewed SHA256SUMS.txt.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import urllib.error
import urllib.parse
import urllib.request


REPOSITORY = "Ech35/nekodrop"
TAG = "rtl8812au-3.1.3-rc1"
BUILT_COMMIT = "0626e4fad40ed00f960734ed4f9f9ea72326ca15"
ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def github_credential():
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")
    result = subprocess.run(
        ["git", "-c", "credential.interactive=never", "credential", "fill"],
        input="protocol=https\nhost=github.com\npath=Ech35/nekodrop.git\nusername=Ech35\n\n",
        capture_output=True, text=True, env=env, cwd=ROOT)
    if result.returncode:
        raise RuntimeError("GitHub Git login is required before publishing")
    values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    if not values.get("password"):
        raise RuntimeError("Git Credential Manager did not return a GitHub credential")
    return values["password"]


def api(path, token, method="GET", payload=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "RTL8812AU-rc1-publisher",
               "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request("https://api.github.com" + path, data=data,
                                     headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=45) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    assets = args.assets.resolve()
    expected = {}
    for line in (assets / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
        checksum, name = line.split("  ", 1)
        if Path(name).name != name:
            raise RuntimeError("Asset names must be plain filenames")
        if digest(assets / name) != checksum:
            raise RuntimeError("Asset hash differs from the reviewed manifest: " + name)
        expected[name] = checksum
    # The checksum file is an asset too, although it cannot list its own digest.
    expected["SHA256SUMS.txt"] = digest(assets / "SHA256SUMS.txt")
    if len(expected) != 6:
        raise RuntimeError("rc1 must contain exactly six reviewed release assets")
    metadata = json.loads((assets / "release-metadata.json").read_text(encoding="utf-8"))
    if metadata["installer_source_commit"] != BUILT_COMMIT or metadata["release_tag"] != TAG:
        raise RuntimeError("Asset metadata is for a different release")
    if not args.publish:
        print(json.dumps({"verified_assets": len(expected), "network_used": False,
                          "release_tag": TAG}, indent=2))
        return

    token = github_credential()
    if api("/user", token)["login"].lower() != "ech35":
        raise RuntimeError("The GitHub login is not the intended repository owner")
    api(f"/repos/{REPOSITORY}/commits/{BUILT_COMMIT}", token)
    reference = api(f"/repos/{REPOSITORY}/git/ref/tags/{TAG}", token)
    if reference["object"]["type"] != "commit" or reference["object"]["sha"] != BUILT_COMMIT:
        raise RuntimeError("Publish the exact lightweight rc1 tag before uploading assets")
    try:
        release = api(f"/repos/{REPOSITORY}/releases/tags/{TAG}", token)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        release = api(f"/repos/{REPOSITORY}/releases", token, "POST", {
            "tag_name": TAG, "target_commitish": BUILT_COMMIT,
            "name": "NekoDrop 3.1.3 - RTL8812AU candidate rc1",
            "body": (ROOT / "docs/rtl8812au-release.md").read_text(encoding="utf-8"),
            "draft": True, "prerelease": True, "make_latest": "false"})
    existing = {asset["name"]: asset for asset in release["assets"]}
    for name, checksum in expected.items():
        if name in existing:
            if existing[name].get("digest") != "sha256:" + checksum:
                raise RuntimeError("An existing release asset has a different digest: " + name)
            continue
        if not release["draft"]:
            raise RuntimeError("A published release is missing an expected asset; inspect it first")
        file_path = assets / name
        connection = http.client.HTTPSConnection("uploads.github.com", timeout=45)
        path = f"/repos/{REPOSITORY}/releases/{release['id']}/assets?" + urllib.parse.urlencode({"name": name})
        try:
            with file_path.open("rb") as file:
                connection.request("POST", path, body=file, headers={
                    "Authorization": "Bearer " + token, "User-Agent": "RTL8812AU-rc1-publisher",
                    "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                    "Content-Type": "application/octet-stream", "Content-Length": str(file_path.stat().st_size)})
                response = connection.getresponse()
                body = response.read()
                if response.status != 201:
                    raise RuntimeError(f"Asset upload failed: {name} (HTTP {response.status})")
                asset = json.loads(body)
        finally:
            connection.close()
        if asset.get("digest") != "sha256:" + checksum:
            raise RuntimeError("GitHub's uploaded asset digest differs: " + name)
        print("Uploaded and verified " + name, flush=True)
    verified = api(f"/repos/{REPOSITORY}/releases/{release['id']}", token)
    remote_assets = {asset["name"]: asset for asset in verified["assets"]}
    if set(remote_assets) != set(expected):
        raise RuntimeError("The draft contains an unexpected asset set")
    for name, checksum in expected.items():
        if remote_assets[name].get("digest") != "sha256:" + checksum:
            raise RuntimeError("Final draft verification failed: " + name)
    if release["draft"]:
        api(f"/repos/{REPOSITORY}/releases/{release['id']}", token, "PATCH",
            {"draft": False, "prerelease": True, "make_latest": "false"})
    # Verify anonymous access after publication; no credential is sent here.
    public = api(f"/repos/{REPOSITORY}/releases/tags/{TAG}", None)
    public_assets = {asset["name"]: asset for asset in public["assets"]}
    for name, checksum in expected.items():
        if public_assets[name].get("digest") != "sha256:" + checksum:
            raise RuntimeError("Anonymous release verification failed: " + name)
    receipt = {"url": public["html_url"], "tag": TAG, "source_commit": BUILT_COMMIT,
               "assets": [{"name": name, "sha256": checksum,
                           "url": public_assets[name]["browser_download_url"]}
                          for name, checksum in expected.items()]}
    (assets / "publication-receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Published " + public["html_url"])


if __name__ == "__main__":
    main()
