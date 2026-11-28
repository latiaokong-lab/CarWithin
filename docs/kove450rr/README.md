# 凯越 450RR 性能版适配准备

截至 2026-11-28，本目录记录源码分析和离线准备。**已通过 GitHub Actions 生成可供后续重签的未签名 iPhone IPA；没有实车连接、出画、锁屏续传或自动重连的验收结论。** 新增协议模块尚未接入实车链路，IPA 不是已完成 450RR 适配的发布版。

当前分支 `kove450rr-preparation` 基于 CarWithin `cffbf58513558f5ad3976c7497a57d0f3eab1494`。项目下载到 `C:\Users\xshad\CodeBuddy\Kove450RR-CarWithin`，与原来的正字计数项目分开。各仓库版本和关键源文件哈希见 [SOURCES.json](SOURCES.json)。

没有 Mac 时可使用新增的 [GitHub Actions 测试与未签名 IPA 构建流程](GITHUB-ACTIONS.md)。[首次成功运行](https://github.com/latiaokong-lab/CarWithin/actions/runs/46122383215) 已验证 Swift 测试、iOS 编译和 IPA 打包，详细范围见 [验证记录](VALIDATION.md)。

## 源码结论

最有针对性的线索是 MOTO-HUB 的 `PhoneHostedNetwork.kt`：注释明确记载某位车主的 **450RR** 走过“手机提供热点，仪表加入热点”的路径。其配套模块 `EcBtpNetLink.kt` 通过 EC-BTP BLE 协商网络，再将仪表地址交给 EasyConn/PXC 连接层。这比同品牌其他车型的支持更有参考价值，但未标注中国市场性能版的年份或固件，不能替代本车验证。

代码层面的候选路径是：

```text
用户选定仪表 BLE
  → 验证实际 GATT 服务 B360/B363（B364 是尚未实现的变体）
  → EC-BTP CLIENT_INFO 0x30 / 响应 0x30 或 0x58
  → REQUEST_BUILD_NET 0x50
  → 根据仪表 status 决定网络拓扑
  → status=2：用户提供已开启的热点/网络，发送 AP_INFO 0x52
  → 仪表 NETWORK_INFO 0x53：取同网段地址，发送 FINISH 0x51
  → 验证 EasyConn/PXC 探测和回连
  → 复用 CarWithin 本机 CarPlay 与 H.264 输出
```

`KY` 蓝牙名、车型名称、投屏菜单或硬件存在本身都不构成协议确认。不能把 450RR、450 Rally、350RR 的参数互相套用。

## 协议边界

| 候选 | 识别依据 | 现有源码可复用部分 | 待确认事项 |
| --- | --- | --- | --- |
| EC-BTP → EasyConn/PXC | GATT B360/B363、build-net 响应；450RR 热点路径注释 | 本次 EC-BTP 模块；CarWithin `PxcConnection`、`CfmotoOutput` | 具体固件、热点拓扑、应用标识、探测应答、身份协商 |
| ThinkerRide | E0FF 完整 UUID、ThinkerRide 二维码；CQKY_ 仅作提示 | `ThinkerRideBLE/Connection/Protocol`；KoveMirror 参考 | 450RR 是否采用、分辨率、BLE 封包方式；600×1024 和 1280×640 均不能预设为本车参数 |
| EyLink/Erya H.264 | EyLink 二维码、实际握手 | MOTO-HUB `EyLinkProtocol/Transport/BleLink` | 上游主要指向 350RR；实际固件及视频格式 |
| Erya JPEG | 官方凯越 App 对应的 AA BB CC / EY 控制和 JPEG ACK 流 | CarWithin `EryaProtocol/Connection`、`koveInstrument` | 与上行 EyLink H.264 是不同线协议，不能只看 Erya 名称合并 |
| Yunmo JPEG | KY_ADV_ 仅作提示，需实测协议 | CarWithin `YunmoConnection`，端口 8200 | 上游主要指向 625X；不据此判断 450RR |

ThinkerRide 是手机监听 17818/15456/15457、仪表回连、69 字节视频头和 Annex-B H.264。EasyConn/PXC 则涉及仪表 10930 探测以及手机 10920/10921/10922 回连会话。相同编码格式不代表相同投屏协议。

## 已完成的代码

- `Sources/TDSCarKitCore/EcBtpProtocol.swift`：EC-BTP 长度与 XOR 校验、251 字节负载上限、BLE 分片/粘包重组、JSON 命令和 AP_INFO。长度驱动处理保留负载内的换行和嵌套帧字节；超时应调用 `Stream.reset()`。
- `Sources/TDSCarKitCore/EcBtpProvisioning.swift`：纯配网状态机。验证所选设备实际服务后才开始；检查 build-net 能力位；区分授权等待、拒绝、已有网络、手机加入仪表和仪表加入手机；限制授权重试；过滤异网段、自身、广播和网络地址；支持取消和超时。`ready` 仅表示得到地址提示，不代表出画。
- `Tools/kove_inspect.py`：离线分析二维码、服务 UUID、蓝牙通知的协议候选。不联网、不操作仪表，不在报告中输出原始二维码、网络名、密码、MAC 或帧负载。相互冲突的协议证据会阻止自动选型。
- `Tools/KoveEcBtpSmoke.swift` 和 `Tools/test_kove_ecbtp.sh`：独立于 CarPlay 身份和 iOS UI 的 Swift 验证入口。
- `Tools/test_kove_inspect.py`：14 项 Python 测试；信息模板见 [evidence.template.json](evidence.template.json)。

这些 Swift 文件已登记到 Xcode 工程，并由 Swift Package 的核心目标自动收录。**尚未接入 CoreBluetooth 或应用菜单，也不会在启动现有投屏模式时发送任何新增命令。** 这使未确认协议的准备代码可以先独立审阅和验证。

## 实现前必须解决的差异

1. **本机 CarPlay 与手机热点能否并存。** `ReceiverConfiguration.wifiIPv4Address()` 当前限定 `en0`；`ReceiverViewController` 的仪表输出地址也取自该接口。450RR 这条上游路径可能要求使用热点接口。需要先确认接口、路由，以及同一台 iPhone 生成 CarPlay 所需的网络拓扑，不能只把获取地址改成“任意非回环地址”。
2. **iOS 不照搬 Android 的建网步骤。** Android 上游会创建 local-only hotspot 或 Wi-Fi Direct group。本次只接收用户提供的现有网络信息。Apple 的 [NEHotspotConfigurationManager](https://developer.apple.com/documentation/networkextension/nehotspotconfigurationmanager) 配置的是加入现有 Wi-Fi，不能将其当作创建手机热点的实现。手动开个人热点只是待验证候选；是否与同机 CarPlay 兼容尚无结论。
3. **PXC 应用身份与探测应答。** MOTO-HUB `EasyConnClientIdentity.kt` 有应用包名候选阶梯，其注释记载 `isResponse=true`；CarWithin `PxcConnection.probe()` 当前要求命令 `0x70000011` 且 `status=true`，包名来自 mDNS 或本机 App。需要核对真实回包后再加入兼容分支，不能把任意 JSON/端口打开当作同意投屏。
4. **配件身份与 Apple 签名是两件事。** CarWithin 的 [SOURCE-BUILD.md](../../SOURCE-BUILD.md) 说明有效本机 CarPlay 会话还需要配件认证身份，源码不附带；iPhone 安装还需要自己的签名环境。此次没有下载 IPA、提取或写入认证材料。
5. **BLE 连接层仍需实现。** 必须让用户选设备，发现服务与可写/通知特征，等通知订阅成功后按 MTU 排队写入；处理写入确认、超时、断开、旧回调和恢复。状态机的 `send` 事件是待发送意图，不能将完整帧直接假定为一次 ATT 写入；凭据帧不得进入日志。
6. **锁屏、长播、控制和重连均待验收。** CarWithin 现有 `CfmotoOutput` 有重连循环，可复用思路，但 BLE 配网、地址变化和 CarPlay 编码恢复需统一管理。MOTO-HUB iOS 文档明确要求保持解锁调暗屏幕，不能用它证明锁屏续传。普通 App 的 ReplayKit 截屏路线不能替代本机 CarPlay 画面来源。

## 现在可运行的验证

在 CarWithin 根目录，Windows/Python：

```powershell
python -m unittest discover -s Tools -p test_kove_inspect.py -v
python Tools/verify_kove_preparation.py
python Tools/verify_legacy62.py
python Tools/kove_inspect.py docs/kove450rr/evidence.template.json
```

原始实车资料请另存到 `.local/kove450rr/`（已被仓库忽略），不要直接写进公开模板。工具接受 UTF-8/BOM JSON，`ec_btp_rx_hex` 仅放收到的 BLE 通知片段，按原始顺序记录；不混入发给仪表的帧，也不混合多次连接或不同设备。现场不需要为了补资料而主动发送协议命令。

```powershell
python Tools/kove_inspect.py .local/kove450rr/evidence.json --output .local/kove450rr/report.json
```

报告只输出协议候选与缺失项，不会生成车型兼容结论。原始输入可能含有 Wi-Fi 密码和设备标识，应保留在本地。

在具备 Swift 的环境（推荐后续构建使用的 Mac）运行：

```sh
bash Tools/test_kove_ecbtp.sh
# 然后运行现有仪表协议测试；它也涉及真实本机 TCP 监听。
bash Tools/test_motorcycle.sh
```

本机环境为 Windows，没有 Swift/Xcode。上述 Swift 测试与 iOS 编译已在 GitHub Actions 的 macOS runner 执行；测试、编译和打包成功仍不证明蓝牙互通或实车投屏。

## 收到实车资料后的顺序

1. 对照年份、固件、官方 App、二维码、BLE/Wi-Fi 名，确认所用协议；必要时补充所选仪表 GATT 服务信息。
2. 若命中 EC-BTP，优先验证 iPhone 热点模式下本机 CarPlay 的可用性与接口拓扑，再接 CoreBluetooth 配网。
3. 先在停车状态完成 BLE 配网与同网段仪表地址确认，再验证应用标识、PXC 探测回包、回连通道和尺寸协商。
4. 用测试画面验证编码、方向和帧率，再接 CarPlay 的 H.264 输出；分辨率跟协商走。
5. 验证高德/苹果地图、蜂窝数据、导航语音与蓝牙音频路由，随后做锁屏、网络中断、仪表断电和地址变化后的恢复测试。

不为未确认的车型添加“已支持”菜单，也不将纯协议测试、iOS 编译、上游 Android 的成功或其他凯越车型的反馈写成这台 450RR 的成功。

## 许可证与来源

CarWithin 完整组合分发按其 `SOURCE-BUILD.md` 为 AGPL-3.0-only；MOTO-HUB 为 AGPL-3.0。新增 Swift 协议模块和离线工具保留 MOTO-HUB 来源说明，并使用 AGPL-3.0-only。MapaX/KoveMirror 的 MIT 许可证保留在参考仓库；cayco/KoveMirror 虽在 README 声称 MIT，但下载版本没有独立 LICENSE 文件，本次仅分析，未复制其代码。各仓库均保留 `.git` 和远端地址，未向远端推送或发布。
