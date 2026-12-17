# RTL8812AU 官方 USB 框架整合记录

本轮基于官方 NekoDrop v3.1.3，基线 `363fb4b9a7296327181f0f4ea172720c042ba886`，开发分支 `feat/rtl8812au-native-usb`。首轮开发审查包的提交为 `19bbe62`，完整候选安装器的准确提交写入 `candidate-manifest.json`。前一版专用分支与运行中的 Megatron 服务保留。

## 2026-12-16 Dell G3 试用反馈

用户报告已在 Dell G3 安装候选包并试用，反馈“效果不错”。当前状态更新为“G3 已安装并完成初步试用，用户反馈良好”。两个传输方向的具体结果、实际传输速度、关闭后 Realtek WLAN 恢复情况及重启表现待补充记录。

本次核对候选版源码，RTL8812AU 仍限定为 20 MHz 带宽，并关闭 HE80 宣告。带宽与底层收发实现可能影响传输速度。尚无 G3 吞吐量数据或对照测试，不能据此确定当前速度瓶颈。性能调查应先记录传输方向、文件大小、耗时、实际信道及 USB 连接状态，再决定是否调整适配。

候选包中的构建清单、源码包和检查结果保留构建时状态。本节是后续用户反馈，已生成的安装器、源码包及其哈希保持不变。

## 2026-12-17 GitHub 备份与发布准备

已通过 GitHub 连接器建立并上传 [feat/rtl8812au-native-usb 分支](https://github.com/Ech35/nekodrop/tree/feat/rtl8812au-native-usb) 的源码快照。第一次公开快照为 `2eb740443d5a532f7a606813ad41b1c757805094`，其 Git tree 与本地 `45ab403fe588fa9e1043f9e4e908894d19138b15` 完全一致，42 个新增或修改文件均已包含。原始本地提交未改写，另保留 `archive/rtl8812au-local-before-publication-20261217` 分支和包含完整历史的 Git bundle。

发布说明、安装与恢复步骤见 `rtl8812au-release.md`，来源和逐项许可证材料见 `rtl8812au-licenses.md`。`tools/rtl8812au/prepare_release.py` 核验原安装器及源码包哈希、源码 ZIP 完整性和 14 份许可证原文后，生成六个发布附件。`tools/rtl8812au/publish_release.py` 默认只作本地检查，显式传入 `--publish` 才会调用 GitHub，在草稿中逐项上传并核验服务端 SHA-256，然后发布为预发布版并核对匿名访问。

当前安装包尚未发布到 GitHub Releases。本机 Git 缺少登录凭据，网页发布连接连续超时。已向用户请求一次 GitHub 登录授权；授权完成后，将本地分支正常推送以补齐原始提交历史，把轻量标签 `rtl8812au-3.1.3-rc1` 固定到安装器来源提交 `0626e4fad40ed00f960734ed4f9f9ea72326ca15`，再使用发布脚本上传。标签不以 `v` 开头，避免触发沿用的官方自动发布流程。本轮没有重新构建安装器或进行硬件操作。

## 候选包构建时的状态

候选包构建时属于离线开发阶段。代码、编译与模拟检查通过，整合版当时尚未安装到 Megatron。该构建阶段没有运行正常 radio 启动命令、加载固件、替换网卡驱动、停止现有服务或操作用户的 iPhone。

## 本轮实现

RTL8812AU 已成为内置网卡目录中的一个型号，Rust 生产服务与 C# 参考服务保持一致。它使用原有 Realtek radio 文件名、USB 参数和 IPC，复用官方按需接管和归还原厂驱动入口。没有移入旧版 au-only 服务，也没有增加专用模式、USB 优先策略、独立重连设置或客户端界面。

目标绑定 ID 为 `USB\VID_0BDA&PID_8812&REV_0000`。radio 核对一个匹配设备、配置 1、接口 0、alt 0、bulk IN 81、bulk OUT 02/03/04、interrupt IN 85，以及硬件芯片 ID 04。初始化后再次核对 Jaguar1 / 8812A、USB 传输、固件 checksum 与 MCU ready。带宽先限定 20 MHz，实际信道由官方启动流程传入。只有固件与信道状态就绪才开放 AWDL 管道。

USB 实例路径本身常不含 REV。目录允许这类实例进入识别，绑定使用带 REV 的 ID，radio 使用 USB 描述符再次确认。接口子设备、明确的其他修订版和相邻 PID 在自动与手动目录检查中均被拒绝。

## 已验证结果

| 项目 | 结果 |
|---|---|
| Rust 服务单元与模拟测试 | 83 项通过，含新增 RTL8812AU 正常按需启停、缺卡、打开失败和进程异常 |
| Rust Release 服务 `--selftest` | 37 个 profile 通过 |
| C# 参考服务 `--selftest` | 37 个 profile 通过 |
| 官方 WPF 客户端 | Release publish 通过，源码界面未改 |
| 新增 USB 离线检查 | 25 项通过，覆盖 ID 解析、描述符、接口、重复端点、修订版和固件状态 |
| 原无线算法检查 | 7 组通过，原有 119 条输出全部为成功 |
| 实际命名管道测试 | 原 `pipe_server_test` 通过，只使用 `winawdl-radio-test` 测试管道 |
| 错误命令行 | 8 组均在参数解析阶段返回 2，未打开设备或生产管道 |
| Windows PowerShell 5.1 | 安装、诊断、恢复、卸载的 SelfTest 均通过 |
| 原网卡启动方案 | 原 41,526 行保持一致，仅增加 AU 自动与手动 profile |
| Rust / C# 输出一致性 | 新目录均为 43,064 行，逐行一致 |
| 原方案规范化 SHA-256 | `a00c154a096cee1c2f96ca665cd8d21482617634b0c9b7af48217429bb6c63e8`，以 LF 行尾和末尾换行计算 |
| 干净依赖重建 | 从三个固定提交重新导出源码并应用正式补丁顺序，Release 原生构建与检查通过 |
| 固件静态核验 | 52.10，27,054 字节，SHA-256 与固定清单一致 |

完整结果保存在审查包的 `evidence/results.json`，以及 Rust 测试与各构建日志。离线命名管道检查属于 IPC 验证，不能代替无线链路和手机收发。

构建使用 Rust 1.100.1、.NET SDK 8.0.428、MSVC 14.44、Windows SDK 10.0.26100、CMake 3.31.6、Ninja 1.11 和 Python 3.12.10。MSVC 路径含中文时，本轮使用临时 ASCII 盘符映射避免 CMake 生成文件的编码问题。产物哈希以审查包清单为准。

## 从源码重建

常规 Windows 开发环境按仓库 `scripts/fetch-deps.ps1` 和 `scripts/build-radio-rtl.ps1` 构建。本次补丁已经加入原入口，正常打包脚本也会带上扩展后的 WinUSB INF。首轮离线审查包只含开发组件。完整候选安装器采用下文的官方载荷复用流程，含其余 radio、AWDL、协议组件和自包含客户端运行时。

本轮附加工具可在已经准备好的 x64 MSVC 开发环境中只重建受影响部分。依赖来源记录在 `tools/rtl8812au/sources.json`。先准备三个包含固定提交的 Git 源码仓库，运行以下命令导出到一个新的 staging 目录。

```powershell
python -I tools/rtl8812au/stage_sources.py --winawdl C:/src/winawdl --devourer C:/src/devourer --libusb C:/src/libusb --output build/au-native
./tools/rtl8812au/Build-Offline.ps1 -WinawdlSource build/au-native/winawdl -LibusbSource build/au-native/libusb -BuildDir build/rtlradio
cargo test --manifest-path rust/Cargo.toml --locked -p nekodrop-service
cargo build --manifest-path rust/Cargo.toml --locked --release -p nekodrop-service
dotnet publish app/service/NekoDrop.Service.csproj -c Release -o build/card-check
dotnet publish app/client/NekoDrop.csproj -c Release -o build/client-check
```

审查包源码含原生依赖快照。使用快照时可直接将其 winawdl 和 libusb 路径传给 `Build-Offline.ps1`，不必再次导出 Git。构建入口仍保留可重复应用的补丁检查。

离线比较命令如下。baseline 为基线服务生成的 `--dump-radio-launches` 文本，审查包已附本轮原始文本。

```powershell
python -I tools/rtl8812au/verify_offline.py --rust-service rust/target/release/nekodrop-service.exe --csharp-service build/card-check/NekoDropService.exe --radio-build build/rtlradio --baseline C:/review/evidence/baseline-launches.txt --results build/rtl8812au-results.json
```

## 完整候选安装器

`tools/rtl8812au/assemble_candidate.py` 使用经过 SHA-256 核验的官方 v3.1.3 安装包作为未改动组件的来源。它只解包官方文件，替换重建的 Rust 服务和 Realtek radio、扩展的 WinUSB INF 及安装、诊断、恢复脚本，再用 Microsoft Inf2Cat 重建驱动目录，通过包内自测后用原 Inno Setup 脚本生成候选安装器。原有 PCIe 驱动 DLL 与 INF 保持原字节，CAT 按正常打包流程重新生成。候选文件清单会逐项记录哈希并检查修改范围。

这种构建复用了官方预编译组件。此次没有声称重新编译官方全部 radio 或协议程序。官方载荷固定哈希为 `6eebf024bf93b8760656c09325f584c71695cccbdeb2bdb39d633cbabd517108`，来源为同一 v3.1.3 GitHub Release。Inno Setup 6.7.4、解包工具和 WDK 10.0.26100.6584 的来源与校验值见 `tools/rtl8812au/installer_inputs.json`。这些工具仅用于处理构建文件，未执行它们的安装流程或导入证书。

完整候选包的 Rust 服务另外使用 `RUSTFLAGS=-C target-feature=+crt-static` 重建，减少该服务对额外 VC 运行库的依赖。它与首轮开发审查包的二进制哈希不同。其他原版组件仍遵循官方已有依赖要求，换机前需要核对目标机运行环境。

```powershell
$env:RUSTFLAGS = '-C target-feature=+crt-static'
cargo build --manifest-path rust/Cargo.toml --locked --release -p nekodrop-service
python -I tools/rtl8812au/assemble_candidate.py --official-installer C:/downloads/nekodrop-3.1.3-setup.exe --unpacker C:/tools/innounp.exe --inf2cat C:/tools/Inf2Cat.exe --iscc C:/tools/ISCC.exe --service rust/target/release/nekodrop-service.exe --radio build/rtlradio/winawdl_radio.exe --native-sources build/au-native --output build/au-candidate
```

产物 `nekodrop-3.1.3-rtl8812au-candidate-setup.exe` 仍是开发候选，外层安装器未签名，尚未执行安装验收。现场安装时沿用官方的本机驱动目录签名、信任配置和驱动绑定流程，需管理员权限。本轮未执行这些动作。完整安装器打包成功也不能代替 Windows 驱动接管、恢复、重启及 iPhone 双向验证。

## 现场验收与恢复

用户回到设备旁后，需要验证这一版通过官方界面选中外置卡、WinUSB 接管成功、radio 与 awdld 就绪，以及关闭后恢复 Realtek WLAN。现有 Zadig 绑定是否能平滑迁入官方 INF 也要单独记录。然后使用用户的 iPhone 测试两个方向、哈希、较大文件、取消、拔插和重启。5 GHz 的信道 44 / 149 尚未实测，80 MHz 和 HE80 没有启用。

本次没有改变自动选卡顺序。若系统有多张支持的网卡，需用原有网卡设置确认选择，以免官方默认流程选择内置卡。此前独立版的 USB-only 行为不会自动带入这个分支。

恢复代码沿用官方 `installer/restore.ps1`，新增 AU 型号及 Realtek vendor INF 的精确查找测试。实际驱动恢复、WinUSB 新包在拔插后的驱动排名、整个安装器升级与卸载仍待现场验证。若回到此前专用版，需要保留它自己的安装目录和恢复记录，本轮没有覆盖它们。

构建时 Dell G3 的 Windows、BLE、驱动绑定及双向传输均待本机验证。后续 G3 安装和初步试用的用户反馈见本文开头，详细双向验收数据待补充。旧版 Megatron 在固定信道 6 的双向传输结果只证明此前版本的硬件可行性。内置整合版在 Megatron 的现场验收仍没有新增记录。

源代码与固件来源、许可证记录和详细接入文件见 `rtl8812au-plan.md`。审查包不包含设备实例路径、MAC、配对、密钥或个人文件样本。公开发行前仍需整理完整安装包的依赖与固件许可材料。
