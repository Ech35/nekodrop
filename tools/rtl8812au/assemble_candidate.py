"""Assemble an offline installer from pinned official files and rebuilt AU parts.

Only extracts and builds files. Never runs either installer, starts services,
imports certificates, or calls a driver-binding command.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[2]
BASE_SHA256 = json.loads((ROOT / "tools/rtl8812au/installer_inputs.json").read_text())["official_installer"]["sha256"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(root.rglob("*")) if p.is_file()}


def run(log, argv):
    with log.open("wb") as stream:
        subprocess.run([str(arg) for arg in argv], stdout=stream, stderr=subprocess.STDOUT,
                       check=True, timeout=900)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("official-installer", "unpacker", "inf2cat", "iscc", "service", "radio", "native-sources", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    if digest(args.official_installer) != BASE_SHA256:
        raise RuntimeError("Official v3.1.3 installer differs from pinned GitHub release")
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT).strip():
        raise RuntimeError("Commit the candidate sources before assembly")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    args.output.mkdir(parents=True, exist_ok=False)
    out = args.output.absolute()
    evidence = out / "evidence"
    evidence.mkdir()
    extract = out / "official"
    run(evidence / "extract.log", [args.unpacker, "-x", "-m", "-y", "-d" + str(extract), args.official_installer])
    stage = extract / "{tmp}/nekodrop-stage"
    original = inventory(stage)
    if not original or not (stage / "nekodrop.exe").exists():
        raise RuntimeError("Official installer payload was not found")
    shutil.copyfile(args.service, stage / "nekodrop-service-rs.exe")
    shutil.copyfile(args.radio, stage / "radio/nekodrop-radio-rtl.exe")
    shutil.copyfile(ROOT / "driver/winusb/nekodrop_winusb.inf", stage / "driver/nekodrop_winusb.inf")
    for name in ("install", "report", "restore"):
        shutil.copyfile(ROOT / f"installer/{name}.ps1", stage / f"{name}.ps1")
    shutil.copyfile(args.native_sources / "libusb/COPYING", stage / "licenses/libusb-LGPL-2.1.txt")
    shutil.copyfile(ROOT / "docs/rtl8812au-handoff.md", stage / "RTL8812AU-DEVELOPMENT.md")
    run(evidence / "inf2cat.log", [args.inf2cat, "/driver:" + str(stage / "driver"), "/os:10_X64", "/uselocaltime"])
    run(evidence / "service-selftest.log", [stage / "nekodrop-service-rs.exe", "--selftest"])
    for name in ("install", "report", "restore", "uninstall"):
        run(evidence / (name + "-selftest.log"), ["powershell.exe", "-NoProfile", "-File", stage / (name + ".ps1"), "-SelfTest"])
    current = inventory(stage)
    changed = {name for name in original if current.get(name) != original[name]}
    allowed = {"nekodrop-service-rs.exe", "radio/nekodrop-radio-rtl.exe", "driver/nekodrop_winusb.inf",
               "driver/nekodrop_winusb.cat", "driver/winawdl_regproxy.cat", "install.ps1", "report.ps1", "restore.ps1"}
    if changed - allowed or not allowed - {"driver/winawdl_regproxy.cat"} <= changed:
        raise RuntimeError("Unexpected change to official payload: " + repr(changed))
    metadata = {
        "version": "3.1.3 RTL8812AU development candidate", "source_commit": revision,
        "official_installer_sha256": BASE_SHA256, "official_source_commit": "363fb4b9a7296327181f0f4ea172720c042ba886",
        "rebuilt_components": ["nekodrop-service-rs.exe", "radio/nekodrop-radio-rtl.exe"],
        "rust_flags": "-C target-feature=+crt-static", "hardware_tested": False,
        "outer_installer_signed": False, "changed_official_files": sorted(changed),
        "new_files": sorted(set(current) - set(original)), "payload_sha256": current,
    }
    (stage / "rtl8812au-build.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    run(evidence / "iscc.log", [args.iscc, "/Qp", "/DStageDir=" + str(stage), "/O" + str(out),
                                "/Fnekodrop-3.1.3-rtl8812au-candidate-setup", ROOT / "installer/nekodrop.iss"])
    installer = out / "nekodrop-3.1.3-rtl8812au-candidate-setup.exe"
    if not installer.is_file():
        raise RuntimeError("Candidate installer was not generated")
    metadata["setup_sha256"] = digest(installer)
    metadata["setup_size"] = installer.stat().st_size
    (out / "candidate-manifest.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Include both the project archive and exact patched native sources so the
    # changed static-linked radio can be rebuilt against another libusb build.
    archive = out / "nekodrop-source.tar"
    subprocess.run(["git", "archive", "--format=tar", "-o", str(archive), revision], cwd=ROOT, check=True)
    source_zip = out / "nekodrop-3.1.3-rtl8812au-candidate-source.zip"
    with zipfile.ZipFile(source_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as package:
        package.write(archive, "nekodrop.tar")
        package.write(out / "candidate-manifest.json", "candidate-manifest.json")
        for file in sorted(args.native_sources.rglob("*")):
            if file.is_file():
                package.write(file, "native-sources/" + file.relative_to(args.native_sources).as_posix())
    archive.unlink()
    with zipfile.ZipFile(source_zip) as package:
        if package.testzip() is not None:
            raise RuntimeError("Source package CRC failure")
    (out / "SHA256.txt").write_text("".join(f"{digest(p)}  {p.name}\n" for p in (installer, source_zip)), encoding="ascii")
    print("Built candidate", installer.name, installer.stat().st_size, digest(installer))
