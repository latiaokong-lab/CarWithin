# 验证记录：2026-11-28

环境：Windows / PowerShell / Python 3.12；没有 Swift、Xcode 或可用的 WSL 编译环境。

| 检查 | 实际结果 | 证明范围 |
| --- | --- | --- |
| `python -m unittest discover -s Tools -p test_kove_inspect.py -v` | 14 项通过 | Python 诊断工具：EC-BTP 固定帧、每个分片边界、粘包、噪声上限、校验、字段类型、二维码域名边界、协议冲突、脱敏、输入校验和禁止覆盖原始证据 |
| `python Tools/verify_kove_preparation.py` | 通过 | 6 个仓库提交固定、8 个关键上游文件哈希一致；两个 Swift 文件已登记到 Xcode 源文件列表，对象 ID 无重复 |
| `python Tools/verify_legacy62.py` | 通过 | 上游原有 6.2 栈与已有输出模式编号保持不变 |
| `python Tools/kove_inspect.py docs/kove450rr/evidence.template.json` | 正常输出 | 空模板输出 `insufficient_evidence`，不推断成已支持 |
| `git diff --check`（含新增文件的最终补丁） | 通过 | 补丁空白检查 |
| 参考仓库状态 | 5 个参考仓库均干净 | 未修改参考实现，没有运行 Android 构建 |

未执行：

- `bash Tools/test_kove_ecbtp.sh`：Swift 编译和新增纯协议状态机测试，需要 Swift 环境。
- `bash Tools/test_motorcycle.sh`、完整 `swift test`、Xcode iOS 编译、签名与安装。
- BLE 扫描、GATT 订阅/写入、热点配网、PXC 握手、视频出画。
- 450RR 固件匹配、高德/苹果地图、蜂窝数据与音频路由、锁屏、长播、异常重连。

新增 Swift 代码当前是供后续接入的协议模块，尚未由应用 UI 或连接层调用。Python 的参考帧测试不能证明 Swift 的运行结果。没有生成或承诺可用 IPA。

源码分支：`kove450rr-preparation`。本地便携补丁导出到工作区 `deliverables/kove450rr-preparation.patch`，不包含参考仓库、认证材料或用户仪表数据。
