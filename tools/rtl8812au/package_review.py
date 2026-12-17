"""Package local development components and matching sources without installing."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def zip_tree(root, target):
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for file in sorted(root.rglob("*")):
            if file.is_file():
                archive.write(file, file.relative_to(root))
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Package integrity test failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-sources", required=True, type=Path)
    parser.add_argument("--native-build", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT).strip():
        raise RuntimeError("Commit the reviewed changes before packaging")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    args.output.mkdir(parents=True, exist_ok=False)
    kit = args.output
    for source, target in ((ROOT / "build/integrated-service", kit / "components/service"),
                           (ROOT / "build/card-check", kit / "components/csharp-reference"),
                           (ROOT / "build/client-check", kit / "components/client")):
        shutil.copytree(source, target)
    (kit / "components/radio").mkdir(parents=True)
    shutil.copyfile(args.native_build / "winawdl_radio.exe", kit / "components/radio/nekodrop-radio-rtl.exe")
    (kit / "components/driver-source").mkdir()
    shutil.copyfile(ROOT / "driver/winusb/nekodrop_winusb.inf", kit / "components/driver-source/nekodrop_winusb.inf")
    (kit / "docs").mkdir()
    for name in ("rtl8812au-plan.md", "rtl8812au-handoff.md"):
        shutil.copyfile(ROOT / "docs" / name, kit / "docs" / name)
    evidence = kit / "evidence"
    evidence.mkdir()
    for name in ("results.json", "baseline-launches.txt", "integrated-launches.txt",
                 "csharp-launches.txt", "rust-tests.log", "rust-release.log", "client-build.log",
                 "dotnet-build.log", "native-repro-build.log", "source-repro.log"):
        file = ROOT / "build/integration-check" / name
        if file.exists():
            text = file.read_text(encoding="utf-8-sig", errors="replace")
            text = text.replace(str(Path.home()), "<USERPROFILE>").replace(Path.home().as_posix(), "<USERPROFILE>")
            (evidence / name).write_text(text, encoding="utf-8")
    (kit / "README.md").write_text(
        "# NekoDrop RTL8812AU 内置整合离线审查包\n\n"
        "这是开发组件与验证记录，尚非完整安装器。没有在 Megatron 部署或完成本版手机验收。\n\n"
        "以官方 v3.1.3 为基线，沿用官方 USB 按需接管与恢复流程，带宽先限定 20 MHz。\n"
        "components 内包含修改后的 Rust 服务、C# 参考服务、Realtek radio、WinUSB INF 源文件和编译通过的官方客户端。\n"
        "完整安装所需的其他 radio、awdld、协议组件、系统运行时与驱动目录不在此包中。请保留当前安装，待现场验证完整候选包。\n\n"
        "准确提交、文件哈希见 manifest.json。离线结果见 evidence/results.json，接入及重建说明见 docs/rtl8812au-handoff.md。\n"
        "同名 -source.zip 含对应项目源码和原生依赖快照，保留原许可证文件。完整发行的依赖与固件许可材料仍待整理。\n",
        encoding="utf-8")
    shutil.copyfile(ROOT / "LICENSE", kit / "LICENSE")
    files = {file.relative_to(kit).as_posix(): digest(file) for file in sorted(kit.rglob("*")) if file.is_file()}
    manifest = {"base": "v3.1.3", "commit": revision, "branch": "feat/rtl8812au-native-usb",
                "scope": "offline development components, not an installer", "hardware_tested": False,
                "source_pins": json.loads((ROOT / "tools/rtl8812au/sources.json").read_text()), "sha256": files}
    (kit / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    binary_zip = kit.with_name(kit.name + ".zip")
    zip_tree(kit, binary_zip)
    source_zip = kit.with_name(kit.name + "-source.zip")
    with tempfile.TemporaryDirectory(prefix="nekodrop-au-source-") as temp:
        source = Path(temp)
        subprocess.run(["git", "archive", "--format=tar", "-o", str(source / "nekodrop.tar"), revision], cwd=ROOT, check=True)
        shutil.copytree(args.native_sources, source / "native-sources")
        (source / "SOURCE-COMMIT.txt").write_text(revision + "\n", encoding="ascii")
        zip_tree(source, source_zip)
    checksums = kit.with_name(kit.name + ".sha256.txt")
    checksums.write_text("".join(f"{digest(file)}  {file.name}\n" for file in (binary_zip, source_zip)), encoding="ascii")
    for file in (binary_zip, source_zip):
        print(file.name, file.stat().st_size, digest(file))
