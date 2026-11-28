# 使用 GitHub Actions 构建 iPhone 测试包

不需要自己的 Mac。工作流 `.github/workflows/ios-unsigned.yml` 使用 GitHub 的 `macos-15` runner 和预装 Xcode，记录实际工具链版本，然后编译真正的 `iphoneos` arm64 应用。runner 和 Action 的依据见 [GitHub runner 文档](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)、[checkout](https://github.com/actions/checkout) 与 [upload-artifact](https://github.com/actions/upload-artifact)。两个 Action 都固定到本次查询的 v7 提交哈希。

## 工作流做什么

1. 运行 Python 诊断与 IPA 打包器测试、已有模式编号检查。
2. 编译并运行新增 EC-BTP Swift 测试。
3. 运行现有 Swift Package 测试、已有摩托车协议与本机 TCP 测试。
4. 重新生成 Xcode 工程，以 `generic/platform=iOS`、`ARCHS=arm64`、关闭 Apple 签名的配置编译。
5. 测试与 iOS 编译均成功时，将 `.app` 打包为 `Payload/TDSCarKit.app` 结构的 IPA，上传 IPA、提交号、版本、SHA-256 和说明。

测试失败时仍尝试 iOS 编译，以便同时得到编译问题；该情况下不上传 IPA。测试和编译日志分别上传并保留 14 天，失败也会保留已有日志和 `.xcresult`。

工作流只有 `contents: read` 权限，不创建 Release、不自动发布、不导入 Apple 证书或配件认证身份。CI 不需要配置 Secrets。构建 Bundle ID 遵循上游源码构建要求：`com.hanlinzhou.SameDeviceCarPlayPoC`。

## 在自己的 fork 运行

已创建用户的 fork：[latiaokong-lab/CarWithin](https://github.com/latiaokong-lab/CarWithin)，准备代码位于 `kove450rr-preparation` 分支。GitHub CLI 已完成授权；工作区 `.tools/cli/gh.exe` 来自官方发布并通过其 SHA-256 校验，不依赖系统安装。

首次运行：创建 fork，确认其 Actions 可用，再将本地准备代码提交并推送到 `kove450rr-preparation` 分支。此分支的代码/工作流变更会触发 `push` 构建，`ci/kove450rr*` 分支也适用。不要将代码推送到上游作者的仓库。

`workflow_dispatch` 也已配置，但 GitHub 要求工作流文件存在于仓库默认分支，才可手动触发。因此首次推送到非默认分支后，不能假设会出现 Run workflow 按钮。可使用首次 push 触发；如需长期手动触发，将工作流纳入自己 fork 的默认分支后，再在 Actions 中选择要构建的分支。[GitHub 手动运行说明](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow)

## 产物与 Windows 安装

成功的 Actions run 会有 `CarWithin-unsigned-IPA-<run_id>-<attempt>` artifact。下载并解压外层 artifact ZIP，可得到：

- `CarWithin-kove450rr-prep-unsigned.ipa`
- 同名 `.ipa.json`：实际提交号、版本、构建号、架构和验证范围。
- 同名 `.ipa.sha256`：下载后可在 Windows 用 `Get-FileHash` 核对。

这是用于后续重新签名的未签名包，不能直接点开安装。可以交给支持 Windows 的 iOS 侧载签名工具，用自己的 Apple 签名环境签名安装。此次 CI 不要求提供 Apple ID、密码、开发者证书或私钥。

打包器拒绝模拟器/Mac 二进制、加密二进制、未替换的 Bundle ID 和带签名/认证材料的包。打包结构检查不能保证某个签名工具、设备或 iOS 版本一定接受安装。

## 测试包的功能边界

首次云编译验证的是 **CarWithin + 新增离线协议模块** 能否通过测试和编译。新增 EC-BTP 状态机尚未接入应用蓝牙/UI/视频链路，不能据此认为 450RR 已适配。

上游源码不包含本机 CarPlay 所需的有效配件认证身份。无身份也能编译，但安装成功不代表能启动本机 CarPlay；该认证身份与 Apple 侧载签名是不同要求。此工作流不下载其他 IPA，也不自动提取认证资源。见 [上游源码构建说明](../../SOURCE-BUILD.md)。

## 当前验证状态

本地和云端均通过 21 项 Python 测试（14 项诊断 + 7 项打包器），本地还通过原有 6.2 栈/模式编号检查和 actionlint 工作流检查。[首次 Actions run](https://github.com/latiaokong-lab/CarWithin/actions/runs/46122383215) 已完成新增 EC-BTP Swift 测试、已有仪表/TCP 测试和 iOS arm64 编译并产出 IPA。Swift Package 共 115 项测试，其中 113 项通过，2 项因未导入本地配件认证身份而跳过。详见 [验证记录](VALIDATION.md)。
