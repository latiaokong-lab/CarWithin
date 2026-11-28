# 验证记录：2026-11-28

## GitHub Actions 实际结果

[首次成功构建](https://github.com/latiaokong-lab/CarWithin/actions/runs/46122383215) 对应提交 `4f63fa6cefa3c336df3bd050161d98e79ca2a53e`，运行于 macOS 15.8.2、Xcode 16.4、Swift 6.1.2。

- 21 项 Python 测试、原有模式编号检查、新增 EC-BTP Swift 编译与测试、已有摩托车协议/TCP 测试均通过。
- Swift Package：113 项通过、2 项跳过、0 项失败。跳过项是本地配件身份签名与 MFi SAP 验证，原因是没有导入配件认证身份。
- iPhoneOS arm64 Release 编译、未签名 IPA 打包与 artifact 上传成功。
- 已下载 IPA 并验证 SHA-256、ZIP 完整性、真机 arm64 Mach-O 平台、可执行权限、版本/构建号及源提交一致性；包中无配件认证身份或 Apple 签名配置。
- 该版本 IPA 为 3,999,718 字节，SHA-256 为 `76196fa3a8196aa2ad15242db3f345a8bdfae2993561d3b3fe02eb0d283e64b9`。签名安装与实车测试尚未执行。

源码版本检查工具也已修正：开发仓库允许在固定 CarWithin 基线之上继续提交；5 个参考仓库仍要求精确匹配固定版本。

## 初始 Windows 准备记录

环境：Windows / PowerShell / Python 3.12；没有 Swift、Xcode 或可用的 WSL 编译环境。

| 检查 | 实际结果 | 证明范围 |
| --- | --- | --- |
| `python -m unittest discover -s Tools -p test_kove_inspect.py -v` | 14 项通过 | Python 诊断工具：EC-BTP 固定帧、每个分片边界、粘包、噪声上限、校验、字段类型、二维码域名边界、协议冲突、脱敏、输入校验和禁止覆盖原始证据 |
| `python Tools/verify_kove_preparation.py` | 通过 | 6 个仓库提交固定、8 个关键上游文件哈希一致；两个 Swift 文件已登记到 Xcode 源文件列表，对象 ID 无重复 |
| `python Tools/verify_legacy62.py` | 通过 | 上游原有 6.2 栈与已有输出模式编号保持不变 |
| `python Tools/kove_inspect.py docs/kove450rr/evidence.template.json` | 正常输出 | 空模板输出 `insufficient_evidence`，不推断成已支持 |
| `git diff --check`（含新增文件的最终补丁） | 通过 | 补丁空白检查 |
| 参考仓库状态 | 5 个参考仓库均干净 | 未修改参考实现，没有运行 Android 构建 |

初始本地环境未执行（Swift/iOS 构建后来已由上面的云端运行完成）：

- `bash Tools/test_kove_ecbtp.sh`：Swift 编译和新增纯协议状态机测试，需要 Swift 环境。
- `bash Tools/test_motorcycle.sh`、完整 `swift test`、Xcode iOS 编译、签名与安装。
- BLE 扫描、GATT 订阅/写入、热点配网、PXC 握手、视频出画。
- 450RR 固件匹配、高德/苹果地图、蜂窝数据与音频路由、锁屏、长播、异常重连。

新增 Swift 代码当前是供后续接入的协议模块，尚未由应用 UI 或连接层调用。Python 的参考帧测试不能证明 Swift 的运行结果。没有生成或承诺可用 IPA。

源码分支：`kove450rr-preparation`。本地便携补丁导出到工作区 `deliverables/kove450rr-preparation.patch`，不包含参考仓库、认证材料或用户仪表数据。
