"""Export pinned radio dependencies and apply the production patch sequence.

Only reads the reference Git repositories. All changes land in the requested
new staging directory. Does not load firmware, open a device or bind a driver.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))


def export(repository, revision, destination):
    # git archive can already create the empty submodule mount directory.
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination.parent / (destination.name + ".tar")
    subprocess.run(["git", "-C", repository, "archive", "--format=tar", "-o",
                    archive, revision], check=True)
    with tarfile.open(archive) as stream:
        if stream.pax_headers.get("comment") != revision:
            raise RuntimeError("Source archive does not match the pinned commit")
        stream.extractall(destination, filter="data")
    archive.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("winawdl", "devourer", "libusb"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    root = args.output.resolve()
    export(args.winawdl, PINS["winawdl"], root / "winawdl")
    export(args.devourer, PINS["devourer"], root / "winawdl/upstream/devourer")
    export(args.libusb, PINS["libusb"], root / "libusb")
    firmware = PINS["firmware"]
    source = (root / "winawdl/upstream/devourer" / firmware["source_file"]).read_text(encoding="utf-8")
    array = re.search(r"u8\s+" + firmware["array"] + r"\[\]\s*=\s*\{(.*?)\};", source, re.S)
    if not array:
        raise RuntimeError("Pinned firmware array is missing")
    payload = bytes(int(value, 16) for value in re.findall(r"0[xX]([0-9A-Fa-f]{2})", array[1]))
    version = f"{int.from_bytes(payload[4:6], 'little')}.{payload[6]}"
    if (len(payload) != firmware["size"] or version != firmware["version"] or
            hashlib.sha256(payload).hexdigest() != firmware["sha256"]):
        raise RuntimeError("Pinned firmware version, size or SHA-256 differs")
    print("Firmware verified", version, len(payload), firmware["sha256"])
    for name in ("rtl", "usb", "c822", "8812au"):
        subprocess.run([sys.executable, "-I", HERE.parents[1] / "scripts" /
                        ("patch-radio-" + name + ".py"), root / "winawdl"], check=True)
    print("Pinned native source staged at", root)
