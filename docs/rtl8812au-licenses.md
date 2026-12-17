# RTL8812AU 候选版来源与许可证材料

本清单对应基于官方 v3.1.3 的 RTL8812AU 候选安装器。适配后的 Rust 服务和 Realtek radio 由固定源码构建，其余组件取自经过 SHA-256 核验的官方 v3.1.3 安装包，原有第三方声明保留。

## 适配直接使用的源码

| 组件及范围 | 固定来源 | 许可证及材料 |
|---|---|---|
| NekoDrop 客户端、Rust 服务、安装和恢复脚本 | [官方基线 363fb4b](https://github.com/zheznanohana/nekodrop/tree/363fb4b9a7296327181f0f4ea172720c042ba886)，适配安装器来源提交 `0626e4fad40ed00f960734ed4f9f9ea72326ca15` | 根目录 GPL-2.0；各子目录按文件声明。完整项目归档为源码 ZIP 中的 `nekodrop.tar` |
| winawdl `radio/` | [0db7031](https://github.com/raph559/winawdl/tree/0db7031589dc2bca03c0893db341176376962047) | `radio/LICENSE` 为 GPL-2.0；顶层或其他子目录的 MIT 声明不替代这个目录的许可证 |
| devourer、Jaguar1/RTL8812A 芯片实现 | [5392cec](https://github.com/xiaoyueRX/devourer/tree/5392cec53545c352c12bdf42880c4941c844d592) | GPL v2。对应源码及原文保存在 `native-sources/winawdl/upstream/devourer/` |
| libusb，静态链接进 Realtek radio | [87a5563](https://github.com/libusb/libusb/tree/87a55632db62c9bdc58cd31d3ccfa673f1bb017f) | LGPL-2.1，原文为 `native-sources/libusb/COPYING`。提供库源码、radio 源码及构建脚本，可修改库后重新编译链接 |
| `hal/hal8812a_fw.c` 中 `array_mp_8812a_fw_nic` | 同版 devourer，版本 52.10，27,054 字节 | 该 C 源文件头明确声明 GPL v2，完整文件随对应源码提供，不套用其他 Realtek 固件的许可证 |

上述固件字节 SHA-256 为 `ede3943f70b5d5e73bffef4ba9558f424a690c129cec87d693ef94aaed2e6d15`。`tools/rtl8812au/stage_sources.py` 对版本、长度和哈希作核验，项目的补丁和构建脚本随源码提供。

## 沿用的官方组件

安装器原有 `licenses/` 中的 13 份许可证原文全部复制到配套发布材料，逐项哈希与安装器构建清单核对。包括 NekoDrop / ForbiddenItlwm / devourer GPL-2.0、awdld GPL-3.0、winawdl 与 AirDrop 引擎 MIT、libusb LGPL-2.1、MediaTek 驱动声明、Intel / Realtek / MediaTek 固件声明，以及 Wintun 的预编译 DLL 许可证。

`appleid/LICENSE` 另行保留。它只说明包内 Apple ID 组件所附的声明，不把 WirDrop 全仓库或其 vendor 固件统一归为 MIT。此适配没有复制 WirDrop 的网卡代码、TLS 接收器或设备 ID。官方原有来源说明见 `docs/CREDITS.md`；其中对其他子项目的概括仍需结合各文件原文阅读。

Wintun、Windows 自包含运行时和其他未改动的第三方组件保留各自许可证。微软 WinUSB 是 Windows 系统提供的驱动，本包包含的是设备匹配 INF，不将 WinUSB 声明为本项目自己的驱动实现。

## 如何找到和重建对应源码

下载与安装器同页的 `nekodrop-3.1.3-rtl8812au-candidate-source.zip`。其中 `nekodrop.tar` 是准确提交的 Git 归档，`native-sources/` 是构建该 Realtek radio 实际使用的已打补丁源码，保留依赖中的许可证文件。

源文件和构建入口可从本分支查阅。原有其他组件的固定仓库提交及固件哈希保存在 `scripts/fetch-deps.ps1`，NekoDrop 的构建与各组件补丁脚本也在项目归档中。完整安装器复用的官方原包 SHA-256 为 `6eebf024bf93b8760656c09325f584c71695cccbdeb2bdb39d633cbabd517108`。

所有发布附件的校验值见 `SHA256SUMS.txt`。构建时的 `hardware_tested` 字段保留历史值，G3 后续反馈另见交接记录，不用修改构建清单来表示现场进展。
