"""Prepare reviewed rc1 assets without rebuilding or installing the candidate.

The original installer/source hashes and build manifest are immutable inputs.
Use a new output directory for each publication so later feedback cannot silently
replace the artifacts already reviewed or tested on a user's machine.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[2]
EXPECTED = {
    "nekodrop-3.1.3-rtl8812au-candidate-setup.exe":
        "29b27c02dbdd749f5152979ea617a3c6f2632fa126851ac01b52fa5d7c438a2f",
    "nekodrop-3.1.3-rtl8812au-candidate-source.zip":
        "e591c817caeecd4c89173f44d865ee281c9f448750aa2d57884a06f239c722a0",
}
BUILT_COMMIT = "0626e4fad40ed00f960734ed4f9f9ea72326ca15"


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-dir", type=Path, required=True)
    parser.add_argument("--extracted-payload", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.candidate_dir = args.candidate_dir.resolve()
    args.extracted_payload = args.extracted_payload.resolve()
    args.output = args.output.resolve()
    if git("status", "--porcelain"):
        raise RuntimeError("Commit the reviewed release documentation first")
    revision = git("rev-parse", "HEAD")
    branch = git("branch", "--show-current")
    manifest_path = args.candidate_dir / "candidate-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["source_commit"] != BUILT_COMMIT:
        raise RuntimeError("Candidate source commit does not match rc1")
    for name, expected in EXPECTED.items():
        if digest(args.candidate_dir / name) != expected:
            raise RuntimeError(f"Original candidate hash changed: {name}")
    source_zip = args.candidate_dir / next(name for name in EXPECTED if name.endswith(".zip"))
    with zipfile.ZipFile(source_zip) as source:
        if source.testzip() is not None:
            raise RuntimeError("Original source ZIP failed its integrity check")

    # Only publish an explicit set of project documents and license texts.
    # Machine logs, device paths, private samples and local configuration are
    # deliberately not collected by this packaging helper.
    licenses = sorted(
        name for name in manifest["payload_sha256"] if name.startswith("licenses/")
    ) + ["appleid/LICENSE"]
    for name in licenses:
        if digest(args.extracted_payload / name) != manifest["payload_sha256"][name]:
            raise RuntimeError(f"Extracted license differs from the candidate: {name}")

    args.output.mkdir(parents=True, exist_ok=False)
    for name in EXPECTED:
        shutil.copyfile(args.candidate_dir / name, args.output / name)
    bundle = args.output / "nekodrop-rtl8812au-source-history.bundle"
    subprocess.run(["git", "-C", str(ROOT), "bundle", "create", str(bundle),
                    "refs/heads/" + branch], check=True)
    subprocess.run(["git", "-C", str(ROOT), "bundle", "verify", str(bundle)], check=True)

    metadata = {
        "release_tag": "rtl8812au-3.1.3-rc1",
        "release_date": "2026-12-17",
        "repository": "https://github.com/Ech35/nekodrop",
        "branch": branch,
        "documentation_commit": revision,
        "installer_source_commit": BUILT_COMMIT,
        "hardware_feedback": "User reports positive initial Dell G3 trial on 2026-12-16",
        "detailed_bidirectional_acceptance": "pending",
        "installer_rebuilt": False,
        "copied_license_texts": len(licenses),
    }
    metadata_path = args.output / "release-metadata.json"
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    materials = args.output / "nekodrop-rtl8812au-rc1-release-materials.zip"
    with zipfile.ZipFile(materials, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as package:
        for name in ("rtl8812au-release.md", "rtl8812au-licenses.md", "rtl8812au-handoff.md",
                     "rtl8812au-plan.md", "CREDITS.md"):
            package.write(ROOT / "docs" / name, "docs/" + name)
        package.write(ROOT / "LICENSE", "LICENSE")
        package.write(manifest_path, "candidate-manifest.json")
        package.write(metadata_path, "release-metadata.json")
        for name in licenses:
            package.write(args.extracted_payload / name, name)
    with zipfile.ZipFile(materials) as package:
        if package.testzip() is not None:
            raise RuntimeError("Release materials ZIP failed its integrity check")
    files = sorted(path for path in args.output.iterdir() if path.is_file())
    (args.output / "SHA256SUMS.txt").write_text(
        "".join(f"{digest(path)}  {path.name}\n" for path in files), encoding="ascii")
    print(json.dumps({"documentation_commit": revision, "assets": len(files) + 1,
                      "copied_license_texts": len(licenses)}, indent=2))


if __name__ == "__main__":
    main()
