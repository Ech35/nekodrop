# RTL8812AU 内置 USB 接入方案

本轮以官方 v3.1.3 的 `363fb4b9a7296327181f0f4ea172720c042ba886` 为基线，分支为 `feat/rtl8812au-native-usb`。此前 `feat/rtl8812au-usb` 的专用服务和现场产物保留。

使用体验跟随官方 USB 网卡流程。新增 RTL8812AU 识别和必要的 Jaguar1 底层支持，继续使用官方客户端、按需接管、WinUSB 绑定、归还原厂驱动和原有异常处理。网卡选择继续使用官方逻辑，因此系统同时有多张受支持网卡时，应在原有网卡设置中确认实际选中的设备。

目标为 `USB\VID_0BDA&PID_8812&REV_0000`。PnP 实例路径可能没有 REV，绑定 INF 使用带 REV 的硬件 ID，radio 在加载固件前检查实际 bcdDevice、接口、端点和 SYS_CFG2=04。与该 PID 重合的 RTL8812EU 不进入初始化。

本轮先完成开发机上的离线整合和构建。用户暂时不在 Megatron 旁，现场接管、加载固件和手机操作均留待现场验收。

| 接入文件 | 本轮职责 |
|---|---|
| `rust/crates/nekodrop-service/src/card_catalog.rs`、`app/service/CardCatalog.cs` | 同步增加内置目录、官方网卡菜单中的型号和精确匹配检查 |
| `rust/crates/nekodrop-service/src/radio_backends.rs`、`app/service/Radio/RealtekBackend.cs`、`RadioBackends.cs` | 新增 Rtl8812Usb 芯片模块，启动同一个 `nekodrop-radio-rtl.exe --usb 0bda:8812`，带宽为 20 MHz |
| 两侧 `Card`、`RadioLaunchDump` 和 Rust `main.rs` | 原厂 INF 恢复兼容、目录自检和启动方案输出 |
| `rust/crates/nekodrop-service/src/supervisor_mock.rs` | 在官方 Supervisor 模拟环境覆盖按需启停、缺卡、打开失败与异常退出 |
| `scripts/patch-radio-8812au.py`、`scripts/rtl8812au/` | 启用 Jaguar1，接入 USB，核验固件启动，初始化完成后开放 IPC，收发异常时清理 |
| `scripts/build-radio-rtl.ps1`、`.github/workflows/build.yml` | 将新增补丁与离线检查纳入原构建入口 |
| `driver/winusb/nekodrop_winusb.inf`、`scripts/driver-settings.ps1` | 给原 WinUSB 包增加目标 ID，与服务绑定范围一致 |
| `installer/install.ps1`、`report.ps1`、`restore.ps1` | 对齐安装识别、诊断、归还原厂 INF 和恢复自测 |
| `tools/rtl8812au/` | 固定依赖来源、离线源码准备、构建和回归验证 |
| `tools/rtl8812au/assemble_candidate.py`、`installer/nekodrop.iss` | 校验并复用官方 3.1.3 的未改动载荷，重建 WinUSB CAT，生成完整候选安装器。原安装脚本的默认 stage 路径保持一致 |

原有 PCIe INF、BAR 映射、协议引擎和生产 Supervisor 选卡流程没有修改。原网卡启动方案通过基线对比确认。

依赖固定在 `tools/rtl8812au/sources.json`。固件来自同版 devourer 的 `hal/hal8812a_fw.c`，选用 `array_mp_8812a_fw_nic`，版本 52.10，27,054 字节，SHA-256 为 `ede3943f70b5d5e73bffef4ba9558f424a690c129cec87d693ef94aaed2e6d15`。源码准备脚本会重新核验这三个值。

| 来源 | 固定提交 | 许可证记录 |
|---|---|---|
| NekoDrop | `363fb4b9a7296327181f0f4ea172720c042ba886` | 仓库标注 GPL-2.0-only |
| winawdl | `0db7031589dc2bca03c0893db341176376962047` | radio 标注 GPL-2.0-only，其他目录按各自文件声明 |
| devourer | `5392cec53545c352c12bdf42880c4941c844d592` | GPL v2，保留第三方声明 |
| libusb | `87a55632db62c9bdc58cd31d3ccfa673f1bb017f` | LGPL v2.1，本轮静态链接，提供相应源代码 |
| 内嵌 8812A 固件 | 同版 devourer | C 源文件头声明 GPL v2。此记录属于来源核对，公开发行前仍需完成固件与依赖再分发材料审核 |

主要剩余风险为 WinUSB 驱动绑定与归还、精确 REV 条目在拔插后的 Windows 驱动选择、已有 Zadig 绑定迁移、5 GHz 实际收发、USB 掉线清理以及官方升级覆盖本地适配。此前固定信道 6 / 20 MHz 的独立版本成功传输，不能替代本次整合版验收。

现场恢复使用同版 `installer/restore.ps1` 或官方客户端关闭接管。恢复脚本先停止服务，选择该设备的 Realtek 原厂 Net 类 INF，显式绑定后删除 NekoDrop 包并验证设备状态。进入现场前保留当前原厂驱动与已有专用版备份。应验证目标卡恢复正常 WLAN，同时核对有线和蓝牙。完整恢复闭环目前尚未实测。
