"""Check both catalogs, original launch plans and native tests without hardware."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def run(exe, *args, expected=0):
    result = subprocess.run([str(exe), *args], capture_output=True, timeout=60)
    if result.returncode != expected:
        raise RuntimeError(f"{exe.name} {args}: exit {result.returncode}\n" +
                           result.stderr.decode("utf-8", errors="replace"))
    return result.stdout.decode("utf-8-sig").splitlines()


def without_au(lines):
    keep = []
    skip = False
    for line in lines:
        if not line.startswith(" "):
            skip = line.startswith("0BDA:8812 ")
        if not skip:
            keep.append(line)
    return keep


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust-service", required=True, type=Path)
    parser.add_argument("--csharp-service", required=True, type=Path)
    parser.add_argument("--radio-build", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--results", required=True, type=Path)
    args = parser.parse_args()
    results = {"rust_selftest": run(args.rust_service, "--selftest"),
               "csharp_selftest": run(args.csharp_service, "--selftest")}
    rust = run(args.rust_service, "--dump-radio-launches")
    csharp = run(args.csharp_service, "--dump-radio-launches")
    baseline = args.baseline.read_text(encoding="utf-8-sig").splitlines()
    if rust != csharp:
        raise RuntimeError("Rust/C# launch catalogs differ")
    if without_au(rust) != baseline:
        raise RuntimeError("An existing card launch plan changed")
    if sum(line.startswith("0BDA:8812 ") for line in rust) != 2:
        raise RuntimeError("Expected automatic and manual RTL8812AU profiles")
    results["launch_plans"] = {
        "original_rows_unchanged": len(baseline), "integrated_rows": len(rust),
        "rust_csharp_equal": True,
        "original_normalized_sha256": hashlib.sha256(("\n".join(baseline) + "\n").encode()).hexdigest(),
    }
    tests = ("rtl8812au_usb_test", "pipe_server_test", "block_ack_test", "reorder_buffer_test",
             "outgoing_session_test", "dma_address_test", "rate_ladder_test", "frame_capture_test", "channel_width_test")
    results["native_tests"] = {name: run(args.radio_build / (name + ".exe")) for name in tests}
    # Every case must fail in the parser, before a valid USB/PCI launch or IPC.
    bad = ((), ("6", "--usb", "0bda:8812x"),
           ("6", "--usb", "0bda:8812", "--usb", "2357:0150"),
           ("6", "--usb", "0bda:8813"), ("44", "--width", "80", "--usb", "0bda:8812"),
           ("262", "--usb", "0bda:8812"), ("-250", "--usb", "0bda:8812"),
           ("6", "--usb", "0x0bda:8812"))
    for argv in bad:
        run(args.radio_build / "winawdl_radio.exe", *argv, expected=2)
    results["malformed_launches_rejected"] = len(bad)
    results["script_tests"] = {}
    for name in ("install", "report", "restore", "uninstall"):
        results["script_tests"][name] = run(Path("powershell.exe"), "-NoProfile", "-File",
                                                   str(ROOT / f"installer/{name}.ps1"), "-SelfTest")
    results["hardware_access"] = "none; firmware, driver binding and iPhone tests not run"
    args.results.parent.mkdir(parents=True, exist_ok=True)
    args.results.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Passed: {len(baseline)} existing launch rows unchanged, both catalogs equal, "
          f"{len(tests)} native suites, {len(bad)} invalid launches, four script self-tests")
