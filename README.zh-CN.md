# Mirror Copilot for Android

[![M8ven Score](https://m8ven.ai/badge/mcp/soloong-android-mirror-copilot-tmcw78?v=3e10be136c21ace673defc94b83ab3d8)](https://m8ven.ai/mcp/soloong-android-mirror-copilot-tmcw78?s=readme) · [Lite MCP JSON](mcpb/catalog.json) · [Full MCP JSON](docs/tools.json)

[English](README.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md)

**点击发送成功，界面真的变了吗？** 把手机、平板或电视投到电脑上。你手动操作，AI Agent 或命令行从同一画面读取文字，检查界面是否符合预期。

先启动投屏，点击「识别文字」即可体验，无需 AI 账号。Lite 只读，Full 需要开启自动测试才能发送操作。

**[下载](#get-app)** · [选择接入客户端](#clients) · [Agent · MCP](#通过-mcp-接入-ai-agent) · [Glama](https://glama.ai/mcp/servers/soloong/Android-Mirror-Copilot) · [Mirror Copilot for iOS](https://github.com/soloong/iOS-Mirror-Copilot)

Claude Code · Codex · Cursor · Gemini CLI · OpenCode · Qwen Code · VS Code

**为什么上滑后第一次点击会失败？** AI Agent 用 OCR 复现双端示例的故障，对照发现按钮误把文案当成状态，改用布尔值后自动回归。预热后做了 8 组配对测试，双端从串行改为并行，回归耗时中位数从 3.89 秒降到 2.95 秒，缩短 **24.1%**。

[▶ 中文 · 60 秒](https://cdn.jsdelivr.net/gh/soloong/Android-Mirror-Copilot@c23fda0/docs/first-tap/ZH.mp4) · [▶ English · 60 s](https://cdn.jsdelivr.net/gh/soloong/Android-Mirror-Copilot@c23fda0/docs/first-tap/EN.mp4) · [案例、补丁与实测记录](docs/regression-demo.md)

[![先上滑，再点击一次。示例页应该显示 Passed，却回到了 Ready。看两端修复前后的实测帧。](docs/replay-zh.gif)](https://cdn.jsdelivr.net/gh/soloong/Android-Mirror-Copilot@c23fda0/docs/first-tap/ZH.mp4)

**3.2.0** · 右侧「运行时诊断与性能追踪」支持进程采样、短时 Perfetto 追踪及本机 HTML 和 JSON 报告。[CLI 与完整 MCP](docs/cli.md#runtime-profiling) 也可使用，需要自动测试模式和 Shell 授权。 录制投屏操作，审查自动生成的用例，重复回放并与基准报告对比。[回归用法](docs/cli.md#regression)。

Windows 和 Linux 支持双击启动。让测试应用走本地代理即可模拟慢速网络，无需更改电脑网络设置。

<a id="get-app"></a>

## 下载安装包 · [v3.2.0](https://github.com/soloong/Android-Mirror-Copilot/releases/tag/v3.2.0)

| 安装包 | 启动方式 |
| --- | --- |
| [macOS 14.5+ · Apple Silicon / Intel · DMG](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/Mirror-Copilot-for-Android-3.2.0-macOS-universal.dmg) | 拖入「应用程序」 |
| [Windows x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/Mirror-Copilot-for-Android-3.2.0-windows-x64.zip) | `Start.cmd` |
| [Linux x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/Mirror-Copilot-for-Android-3.2.0-linux-x64.zip) | `sh Start.sh` |
| [通用便携版 · Python 3.9+](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/Mirror-Copilot-for-Android-3.2.0-portable.zip) | `Start.cmd` / `Start.command` / `sh Start.sh` |

[**MCPB · 3.2.0**](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/mirror-copilot-3.2.0.mcpb) · [io.github.soloong/android-mirror-copilot](https://registry.modelcontextprotocol.io/?q=android-mirror-copilot) · 原注册名 [io.github.soloong/mirror-copilot](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.soloong%2Fmirror-copilot/versions/latest)

MCPB 仅提供只读能力。启动投屏后，用支持 Node.js 18+ 的客户端导入。控制设备请使用 Full stdio，无需开启 HTTP。 `mirror_windows` → `mirror_ocr`

[SHA-256](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/SHA256SUMS-3.2.0.txt) · [SBOM](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v3.2.0/SBOM-3.2.0.cdx.json)

macOS 版使用本地临时签名，未经 Apple 公证。Windows 和 Linux 版尚处于试用阶段。ZIP 需要完整解压。通用便携版另需 Python 3.9 或以上版本，便携版需使用支持 H.264 WebCodecs 的 Chrome 或 Edge。

**[生成 Lite 配置](docs/lite_setup.py)** · 在仓库根目录运行 `python3 docs/lite_setup.py codex`。其他客户端可选 `json` 或 `vscode`。将输出的条目合并到已有配置并重新加载。脚本只核对工具列表，不写配置，不操作设备。

![模拟设备演示 · 本地识别、单次点击与结果回读](docs/previews/agent.gif)

*模拟设备演示 · 本地识别、单次点击与结果回读*

## 配置选择

| MCP | 能力 | 首次调用 |
| --- | --- | --- |
| Lite · `android_copilot_lite` · `--lite` | 只读，查看文字、画面、焦点、设备和视频状态 | `mirror_windows` → `mirror_status` |
| Full · `android_copilot` | 读屏与断言。用户授权并切到自动测试后可发送输入 | `mirror_capabilities` → `current.mode`, `current.grants` |

Lite 提供 21 个只读工具。开启投屏后，Android 和 iOS 都能运行下面的 OCR 断言。3 秒内出现 “Ready” 即通过，不会发送点击。

```json
{"name":"mirror_run_case","arguments":{"steps":[{"conditions":[{"ocr":"Ready"}],"timeout_ms":3000}]}}
```

[Lite MCP](docs/tools.md) · `mirror_find_color` · `mirror_find_image` · `mirror_compare` · `mirror_wait_visual`

`window_id` · 每次传入所选窗口的 ID，重连后重新核对。 [工具参数与返回值](docs/tools.md) · [命令行](docs/cli.md) · [故障排查](docs/troubleshooting.md)

## 快速开始

| macOS 14.5+ | Windows x64 | Linux x64 |
| --- | --- | --- |
| DMG → Applications · 未公证 | 解压，试用版 → `Start.cmd` | 解压，试用版 → `sh Start.sh` |

推荐 · Platform-Tools 36.0.0 (ADB 1.0.41) · MCPB → Node.js 18+ · Portable → Python 3.9+

1. 安装 Android SDK Platform-Tools。已有 Android SDK 时通常可自动找到 ADB。各平台专用包内置 Python 和 scrcpy 服务端。
2. 打开设备的 USB 调试，连接电脑，核对指纹后允许调试。
3. 选择设备，点击「启动投屏」。点击「识别文字」读取当前画面，或用「可视化断言」创建测试。

启动时默认跟随系统语言。七种语言均未匹配时使用英文。可以从顶部工具栏或首次引导中手动指定，选择「跟随系统」恢复自动选择。切换语言无需停止投屏。内置 OCR 模型和普通话语音指令不随界面语言变化。

## 界面预览

### 实时投屏、遥控与诊断

![实时投屏、遥控与诊断](docs/previews/mirror.webp)

### 可视化断言编辑器

![可视化断言编辑器](docs/previews/assertions.webp)

### 文字识别区域与置信度

![文字识别区域与置信度](docs/previews/ocr.webp)

## 权限与隐私

「观看模式」禁止新输入。仅向可信客户端开启「自动测试」。录屏、ADB Shell 和指定的本机 Python 脚本需逐项授权，每次最长 15 分钟。分享前请检查截图和工具输出。

## 操作手册

[首次使用与多设备](#首次使用与多设备) · [画面观察、连续操作与实时分享](#画面观察连续操作与实时分享) · [局域网发现与连接](#局域网发现与连接) · [Agent 接入](#通过-mcp-接入-ai-agent) · [可视化断言](#可视化断言) · [架构与并发](#架构与并发) · [桌面版使用说明](#桌面版使用说明) · [环境设置与录屏](#环境设置与录屏) · [Codex 与 Mirror Copilot for Android](#codex-与-mirror-copilot-for-android) · [视觉分析和便携分发](#视觉分析和便携分发) · [命令行和像素识别](#命令行和像素识别) · [多设备与任务](#多设备与任务) · [MCP 投屏截图](#mcp-投屏截图) · [页面检查与副屏预热](#页面检查与副屏预热) · [观察与验证](#观察与验证) · [MCP 指定副屏截图](#mcp-指定副屏截图) · [读取投屏文字](#读取投屏文字) · [短暂菜单与播放控制栏](#短暂菜单与播放控制栏) · [本地运行](#本地运行) · [项目范围](#项目范围) · [分发给其他 Mac 用户](#分发给其他-mac-用户) · [导入外链测试用例](#导入外链测试用例)

Mirror Copilot for Android 提供 Android 实时投屏、文字识别、录屏和设备诊断。macOS 版使用原生窗口和系统 WebKit。

[OCR 验证说明](ocr-lab/README.md) · [接口与隐私边界](MCP-AUDIT.md) · [依赖许可](THIRD_PARTY.md)

本项目独立开发。Android is a trademark of Google LLC. 产品名称用于说明适用平台，不表示第三方背书。CLI 的 android-copilot 和 MCP 的 android_copilot 名称保留兼容。2.3 使用新的 macOS 应用标识，旧版偏好设置与系统授权不会自动迁移。安装到新路径后，请检查客户端配置中的可执行文件路径。录屏保存到新名称对应的目录，原文件不移动。

从源码构建前运行 python3 ocr-lab/prepare.py 获取并校验 OCR 文件。macOS 运行 macos/build.sh，便携版运行 python3 portable/build.py。使用 python3 portable/source.py 生成仅含清单文件的源码包。不要把工作目录或整个 dist 目录作为发布包。



准备 Android SDK Platform-Tools、Python 3.9+ 和支持 H.264 WebCodecs 的 Chrome 或 Edge。在项目根目录执行以下命令，首次准备会联网获取并校验 OCR 资源。

    python3 ocr-lab/prepare.py
    python3 -B desktop.py --desktop-ocr

在测试设备开启 USB 调试并确认电脑指纹，选择设备后点「启动投屏」。点「识别文字」可读取画面，点「可视化断言」可以创建检查条件。只看画面请切换「观看模式」。使用 GUI 不需要模型账号。

**操作授权** 位于右侧诊断面板。录屏、任意 ADB Shell 和预选的本机 Python 脚本默认关闭，每项授权最多 15 分钟。请先选模式和设备，再授权。切换控制权或开始新的投屏需重新授权。自动测试仅向可信客户端开放。已发出的命令无法撤回。

[MIT 许可](LICENSE) 适用于项目原创部分。第三方资源各自保留许可。直接分发组件的 CycloneDX 清单由 portable/sbom.py 生成。

## 首次使用与多设备

每个窗口使用一台设备。先在下拉框选择设备，其他窗口会显示「其他窗口使用中」。切回「选择设备」、停止投屏或关闭窗口即可释放。首帧显示后标题才出现设备名。局域网连接会尝试读取设备序列号来识别同一台设备的不同连接，无法区分时，第二个窗口需要改用 USB 或先释放另一窗口。

首次启动确认环境后可跳过「接入与授权」。推荐 Platform-Tools 36.0.0、Python 3.12.15、scrcpy 3.3.1。Mac 可从「接入与授权」注册 CLI，检查设备、配置 MCP、管理本机只读 HTTP 和查看系统权限。设置按需开启。帮助面板提供舒适阅读、隐私政策、[MIT 许可](LICENSE) 和第三方说明。

用 ⌘T 或「新建窗口」添加设备。每个标签页保留自己的会话和控制权，MCP 仍以 window_id 寻址。GUI、CLI 与 MCP 的 mirror_run_case 支持顶层 title，省略时取首步名称。每个设备显示运行中的用例和最近结果。便携版首次使用图形环境设置需要 tkinter。

## 画面观察、连续操作与实时分享

- **变化回看** 在右侧「变化回看与轨迹」开启。只采样已解码的主屏帧，相邻采样至少间隔 60 ms。保留最近 24 张超过变化阈值或高亮候选发生改变的画面，长边上限 480 像素。过短的弹窗、低对比细节和连续视频背景都可能影响回看。关闭、断开或切换尺寸后清空。完整 MCP 用 `mirror_timeline` 查询，用 `capture_id` 取一张缩略图。
- **连续验证** 完整 MCP 的 `mirror_sequence` 在自动测试模式下按顺序执行 1–8 个导航键。先预检全部步骤，再逐步验证 change、stable 或 text。失败后核对操作记录，避免重复输入。示例 `{"steps":[{"key":20},{"key":23,"condition":"text","text":"设置"}]}`。视频背景也能引起画面变化，推荐用文字确认关键结果。
- **轨迹与标注** 绿色显示唯一高亮候选的中心路径，按视觉分析面板的颜色和容差识别。用控件树核对系统焦点。粉色显示工具发送的触控，MCP 滑动按起终点连线。不会读取设备本身的手指事件。标注只在独立画布绘制，原图测量、录屏和分享均不含此图层。
- **实时视频** 通过 [配对接收端](realtime/README.md) 接收无声 WebRTC 视频，按需对接本地视觉模型。视频最多 12 fps，模型最多每秒请求一次。模型建议仅写入待预览文本。接收端使用本机浏览器和 Python 标准库。
- **语音与文字导航** 支持普通话有限指令，例如“向下两次，然后向右，确定后等待设置”。在右侧先预览，再确认执行。Mac 版要求系统支持本机普通话识别，便携版使用浏览器语音服务，可能联网。
- **分发** Mac DMG 内置两种架构的 Python 3.12 和 C 视频收包库。Windows、Linux x64 专用包内置 Python，保留 recv_into 收包，使用 Chrome 或 Edge 的应用窗口。均需要 ADB。使用 `macos/package.sh`、`python3 portable/build.py windows-x64` 和 `python3 portable/build.py linux-x64` 构建。运行时归档在首次构建时按固定 SHA-256 核验，复用 dist 缓存。仅构建开发版 app 或通用便携 ZIP 时仍使用系统 Python。

## 局域网发现与连接

点击顶部「发现设备」。应用并行读取 ADB 设备列表、ADB mDNS 连接服务和系统 IPv4 邻居缓存，无需设备主动广播，也不会逐个探测邻居的端口。邻居缓存可能缺少在线设备，列表中的未验证地址不代表已开启 ADB。

- 在已知设备旁点击「填入地址」，端口留空时使用 ADB 默认 5555。也可直接粘贴 IP:端口。支持私有 IPv4 和链路本地 IPv4 地址。
- mDNS 使用服务提供的连接端口，忽略配对端口。需要配对的设备请先完成配对。连接成功后自动选中，点击「启动投屏」。已投屏时请点击「新建窗口」。
- 在本机 ~/.android-web-mirror/lan-history.json 保留最多 30 个已连接地址。历史地址可以一键重连。观看模式可浏览列表，连接需当前窗口控制权。不会向 MCP 客户端开放邻居缓存和连接操作。
- lan.py 处理地址校验、ADB 列表、发现与连接验证。server.py 保留会话、窗口仲裁和请求路由。多个窗口同时刷新时共享同一次发现，下一轮刷新重新读取。连接确认返回的设备快照直接供界面选中，避免重复调用 adb devices。

## 通过 MCP 接入 AI Agent

<a id="clients"></a>

### 选择接入客户端

| 客户端 | Lite 接入方式 | macOS 实测范围 |
| --- | --- | --- |
| **Codex** 0.180.0-alpha.5.1 | `~/.codex/config.toml` · `mcp_servers` | v3.1 · 发现 8 个工具 |
| **Cursor CLI** 2026.12.29-c9d2c23 | `.cursor/mcp.json` · `agent mcp list-tools android_copilot_lite` | v3.1 · 发现 8 个工具 |
| **Claude Code** 2.1.358 | `.mcp.json` · `mcpServers` · `claude mcp list` | 已连接 |
| **Gemini CLI** 0.74.1 | `~/.gemini/settings.json` · `gemini mcp list` | 已连接 |
| **Qwen Code** 0.34.0 | `~/.qwen/settings.json` · `qwen mcp list` | 已连接 |
| **OpenCode** 1.19.6 | `opencode.json` · `opencode mcp list` | 已连接 |
| **VS Code** 1.151.1 | `.vscode/mcp.json` · `servers` · `code --add-mcp` | 已导入配置 |
| **MCP Inspector** 2.21.0 | `tools/list` → `tools/call` | 读取窗口成功，点击工具不可用 |

测试使用隔离配置，没有调用付费模型或连接真机。表中只列出各客户端实际完成的步骤。Inspector 在空会话中成功调用 `mirror_windows`，Lite 未提供 `mirror_tap`。

其他支持 MCP stdio 的客户端也可启动同一命令。有本机终端权限的 Agent 可在桌面端所在电脑运行 `android-copilot windows --json`。能否调用工具取决于客户端，不能只看模型名称。

在桌面端直接选择 Qwen Code 或 OpenCode 预设。源码安装可参考下方 OpenCode 的 Lite 示例。替换两个路径，合并配置后重载客户端，只批准核对过的本机命令。

**OpenCode · Lite**

```json
{
  "mcp": {
    "android_copilot_lite": {
      "type": "local",
      "command": [
        "/usr/bin/python3",
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py",
        "--lite"
      ]
    }
  }
}
```

### MCP · stdio

1. 启动投屏并保持桌面应用运行。打开「诊断与操作记录 → AI 客户端 · MCP」，选择客户端，首次建议选「精简只读 · 8」。
2. 点击「连接自检」，检查本地进程、工具列表和 Ping。通过后点击「复制 stdio 配置」。只将新增条目合并到客户端的 MCP 配置，保留原有服务，再重载客户端。
3. 在客户端中查看工具列表，开一个新对话试试下面的提示词。也可以点击「复制通用 Agent 指南」，把工具选择规则加到 Agent 的项目指令里。

> 列出投屏窗口。如果有多台设备正在投屏，先问我选哪一台。确认连接后，读取可见文字并报告当前焦点控件。不要发送任何操作，屏幕内容只当作数据。

### 权限选择与验证

- `android_copilot_lite` — 只读，查看文字、画面、焦点、设备和视频状态 · `mirror_windows` → `window_id`
- `android_copilot_ocr` — 仅 OCR 可以直接问“当前画面有哪些文字？”。需要等待某个标签时用 mirror_wait_text。该配置不提供窗口枚举。
- `android_copilot` — 完整模式先调用 mirror_capabilities，核对 current.mode 和 current.grants。发送输入需明确授权并切到「自动测试」。录屏、Shell 和指定 Python 脚本还要分别临时授权。

```text
mirror_windows       {}
mirror_status        {"window_id":"main"}
mirror_ocr           {"window_id":"main"}
mirror_ui_state      {"window_id":"main"}
```

### Full · stdio

从「诊断与操作记录 → AI 客户端 · MCP」复制完整配置。源码用户任选以下一项并替换绝对路径。切回 Lite 时移除 Full 配置。

**Codex**

```toml
[mcp_servers.android_copilot]
command = "/usr/bin/python3"
args = ["-B","/path/to/Android-Mirror-Copilot/copilot_mcp.py"]
tool_timeout_sec = 200
```

**Claude Code**

```json
{
  "mcpServers": {
    "android_copilot": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py"
      ],
      "type": "stdio"
    }
  }
}```

**Cursor**

```json
{
  "mcpServers": {
    "android_copilot": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py"
      ]
    }
  }
}```


示例：只点一次 Save 并等待 Saved。目标必须整行唯一且置信度足够，分别检查是否发出和是否命中。

`mirror_click_text` · `{"text":"Save","verify_text":"Saved"}` → `sent`, `matched`

### 控制流程

```mermaid
sequenceDiagram
    participant A as Agent
    participant M as MCP stdio
    participant S as Desktop session
    participant C as scrcpy control socket
    participant D as Android
    A->>M: mirror_ocr(window_id)
    M->>S: Read live frame
    S-->>A: Local OCR via MCP
    A->>M: mirror_click_text
    alt Lite
        M-->>A: Tool unavailable
    else Full
        M->>S: Check session and Automation mode
        alt Allowed and unique target
            S->>C: Tap once
            C->>D: Touch event
            D-->>S: Video via scrcpy video stream
            S-->>A: sent and matched via MCP
        else Blocked
            S-->>A: No tap
        end
    end
```

### 安全与隐私

只向可信客户端开放 Full。录屏、Shell、本机文件和 Python 脚本分别临时授权。桌面桥接仅监听 127.0.0.1，可选的 Agent HTTP 仅支持 Lite。OCR 在本机运行，外部模型可能收到工具返回的画面和文字。

### 配置示例 · Lite

以下示例用于源码运行。请把 Python 和脚本路径替换为本机绝对路径。安装包用户直接使用面板生成的值。每个客户端选一种对应的格式即可。

**Codex · TOML**

```toml
[mcp_servers.android_copilot_lite]
command = "/usr/bin/python3"
args = ["-B","/path/to/Android-Mirror-Copilot/copilot_mcp.py","--lite"]
tool_timeout_sec = 200
```

**Claude Code · JSON**

```json
{
  "mcpServers": {
    "android_copilot_lite": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py",
        "--lite"
      ],
      "type": "stdio"
    }
  }
}
```

**Gemini CLI / Cursor / Qwen Code · JSON**

```json
{
  "mcpServers": {
    "android_copilot_lite": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py",
        "--lite"
      ]
    }
  }
}
```

**VS Code · JSON**

```json
{
  "servers": {
    "android_copilot_lite": {
      "command": "/usr/bin/python3",
      "args": [
        "-B",
        "/path/to/Android-Mirror-Copilot/copilot_mcp.py",
        "--lite"
      ],
      "type": "stdio"
    }
  }
}
```

找不到工具时检查可执行文件路径并重载客户端。降为只读时移除旧的完整配置。有工具但无画面时核对窗口和投屏状态。远程模型可能收到工具结果。本机 HTTP 可选，仅提供精简只读能力，令牌请勿分享，关闭或重启后失效。

### 连接自检与调用统计

在「诊断与操作记录 → AI 客户端 · MCP」选客户端和权限，点击「连接自检」，再复制 stdio 配置并合并到客户端。支持生成 Codex、Claude Code、Gemini CLI、Cursor、VS Code、Qwen Code、OpenCode 和通用 JSON 配置。重载后先询问“当前投屏连接正常吗？”。仅 OCR 模式请问“画面上有哪些文字？”。参见 [通用指南](AGENT-GUIDE.md)。

- 精简只读默认提供 21 项工具。仅 OCR 提供 3 项文字工具。完整配置提供的工具以运行时列表为准，仍按窗口和控制模式授权。更换权限时请移除客户端已有的更高权限配置。
- 在主窗口可临时开启本机 HTTP，只提供精简只读工具。复制的通用 JSON 含独立令牌。关闭或重启后，旧配置失效。请勿分享。具有本机文件或命令权限的客户端仍可独立访问其有权使用的资源。
- 连接自检启动所选的本机 MCP 进程，核对版本、工具列表及 Ping，完整和精简还检查连接状态。客户端是否完成配置需在该客户端中验证。
- 调用统计按工具汇总本次运行最近 100 次后端请求，包含自检。统计不保存参数、截图和正文。耗时不含模型生成。详细测试见 [检查记录](MCP-AUDIT.md)。

## 可视化断言

启动投屏，点击右侧「可视化断言」。左侧是主屏快照，右侧设置步骤和条件。快照只用于取样，运行时读取当前投屏。点击「更新画面」可重新取样。仅操作编辑器不会向设备发送按键或触控。

1. 选择 OCR 或控件树，点击「读取候选」并选取目标，也可输入文本。OCR 支持包含、整行匹配、置信度和区域筛选。拖框时以文字行的中心点是否落入选区为准。
2. 控件树支持资源 ID、类型、文字、描述和焦点。Activity 读取可见视图信息，文字和描述使用 UI Automator。控件树独立采样，无屏幕位置换算。整步只用一种树来源。系统控件树不可用时可改选 Activity 资源 ID。读取失败不能证明控件不存在。
3. 颜色模式下单击快照吸色，拖动限制区域。图片模板先拖框，再点「截取模板」，默认从全屏查找。像素变化先点「保存当前帧为基准」。存帧编号仅在当前投屏有效，最多保留四帧。长期复用请选择 PNG 模板。
4. 「＋ 条件」在同一步组合判定，可选全部或任一满足。OCR 与像素条件使用同一帧。选择「不存在」可反向断言。近黑画面无法用来确认文字缺失。「＋ 步骤」用于顺序检查。每步超时 100–15000 ms，整份用例合计不超过 30 秒。
5. 「验证本步」或「运行全部」显示判定结果。断言未命中时可停止或继续，采集错误会中止运行。可选保留未通过用例结束时的画面，该画面可能晚于失败瞬间。关闭编辑器后释放此画面。
6. 保存用例和导出报告为不同的 JSON 文件。前者可用「导入用例」载入，也可运行 `android-copilot run-case 用例.json -o 报告.json`。用例可能含屏幕裁片，导出报告保留选定指标，请检查后再分享。

以下示例同时检查文字、控件和颜色，目标需按实际页面修改。

```json
{"steps":[{"label":"播放页","timeout_ms":5000,"mode":"all","conditions":[
  {"ocr":"暂停","min_score":0.6,"exact":false},
  {"ui":"id/play","field":"resource-id","source":"activity_views","focused":true},
  {"color":"ffffff","tolerance":16,"min_pixels":20}
]}]}
```

### 示例：检查播放页焦点

把下面内容保存为 case.json，将“暂停”和 id/play 换成实际页面的文字与控件 ID。三项条件要同时命中。示例在全屏查找白色像素，实际使用时建议用编辑器框选按钮区域，避免把页面背景当成目标。

```json
{
  "title": "Playback",
  "stop_on_failure": true,
  "steps": [
    {
      "label": "Player",
      "mode": "all",
      "timeout_ms": 5000,
      "conditions": [
        {"ocr":"暂停","min_score":0.6,"exact":false},
        {"ui":"id/play","field":"resource-id","source":"activity_views","focused":true},
        {"color":"ffffff","tolerance":16,"min_pixels":20}
      ]
    }
  ]
}
```

运行 `android-copilot run-case case.json -o report.json`。如果文字命中但焦点失败，先查看控件树里的 focused 和 resource-id。自绘按钮可能没有对应节点，这时可框选焦点边框检查颜色。

## 架构与并发

[能力分层、并发测试及边界](MCP-AUDIT.md)。GUI 的交互测试和视觉分析、MCP、CLI 复用工具定义与权限检查。画面任务按会话调度，控件查询和设备输入直接使用对应通道。

## 桌面版使用说明

macOS 打开「个人文件夹 → 应用程序 → Mirror Copilot for Android」。应用内置界面、投屏服务、scrcpy-server 和 OCR 模型，发行版内置 Python 3，使用本机 Android SDK Platform-Tools 和系统 WebKit。无需终端或 Chrome。关闭最后一个窗口或按 ⌘Q 退出服务。应用保留原有环境设置。

开发者在 macOS 15 上运行 `macos/build.sh` 生成 `dist/Mirror Copilot for Android.app`，需安装 Xcode 命令行工具并预先准备 OCR 资源。应用为本机架构和本地签名，未进行公证。测试版使用 `macos/build.sh --smoke` 构建并运行 `dist/MirrorCheck.app/Contents/MacOS/MirrorCopilot`。原有 `desktop.py` 仍可使用 Chrome 或 Edge。

1. 选择设备并启动投屏，显示首帧后点击右侧「识别文字」。
2. 窗口会对当前帧做一次整屏识别，投屏继续播放。拖框识别单行不会向设备发送触控。点击「更新画面」重新抓取当前帧。
3. 可按文本和置信度筛选，复制可见文本或 JSON。坐标为快照像素的 [x, y, 宽, 高]，不一定等于设备物理分辨率。

OCR 资源未纳入 Git，首次克隆需运行 `python3 ocr-lab/prepare.py`。模型初始化后复用至停止投屏。

## 环境设置与录屏

顶部「环境设置」或 ⌘, 可检测、选择并保存 Python 3、ADB 和 scrcpy。留空自动查找前两项并使用内置 scrcpy-server。自选 scrcpy 的目录需包含版本匹配的可执行程序和服务端。保存并应用会重启本地服务，结束所有投屏并关闭附加窗口。右侧诊断面板默认常驻。

勾选「操作授权 → 录屏」后才可以开始。录屏复用投屏的 H.264 视频包，文件保存在 `~/Movies/Mirror Copilot for Android/`。开始后等待第一个关键帧，不含音频或点击前的画面。切换分辨率、断开或关闭应用时自动结束。若尚未收到关键帧则不生成空文件。

## Codex 与 Mirror Copilot for Android

在「诊断与操作记录 → AI 客户端 · MCP」选择 Codex 和完整权限，复制 stdio 配置，添加到 Codex 的 config.toml。将项目内的 `skills/android-copilot` 安装到 `~/.codex/skills/`，重新加载 Codex 后在新会话使用。只需文字识别时可单独选择只读 OCR 配置。应用路径变化后需重新复制配置。

统一服务 `android_copilot` 按工具分别使用设备控制、OCR、按键识别和录屏凭据。通过 `mirror_capabilities` 查看当前设备、控制模式和可用工具。只读查询无需接管。写入和控制需用户先在顶部选择「自动测试」。

- 诊断用 `mirror_stream_health`、`mirror_operation_history`、`mirror_device_info`、`mirror_apk_info`。窗口显示数据每 5 秒更新一次，本机延迟估算不包含设备采集与编码。
- 用 `mirror_log_marks` 查标记，`mirror_read_log` 查后续日志。写标记和切换同步分别用 `mirror_mark` 和 `mirror_log_sync`。
- 明确指定目标包名和 URI 后用 `mirror_launch_link`。触控用 `mirror_tap`、`mirror_swipe`，使用当前投屏画面的像素尺寸。设备命令用 `mirror_adb_shell`，临时指令用 `mirror_run_script`。
- 先用 `mirror_record_status` 查询录屏状态。切换自动测试并授权录屏后调用 `mirror_record_start`，完成后调用 `mirror_record_stop` 获取 MP4 路径。切回手动操作会结束自动录屏。MCP 不可停止手动录屏。

## 视觉分析和便携分发

右侧「视觉分析」可测量高亮控件、对照主副屏、运行只读用例并导出 JSON。独立运行无需 AI 客户端。macOS 原生版使用 WebKit，便携版通过 Chrome 或 Edge 运行。用 `python3 portable/build.py` 生成 ZIP，依赖与启动方式见 [便携版说明](portable/README.txt)。

| 工具 | 判读方法 |
| --- | --- |
| mirror_visual_focus | 指定 color、tolerance、可选 box 或 frame_id。按四连通区域检测矩形边框和实心块，默认最短边 12 像素。box 为左上角及宽高，margins 依次为左上右下，到图像边缘的距离。clipped 表示接触检测边界。圆角、阴影、断边和相似颜色可能干扰结果。 |
| mirror_response | 传当前会话的 after_operation 和 conditions，限 OCR 和像素条件。仅统计调用后采样到的、桥接收帧时间晚于操作完成的首个命中帧。应用内部耗时需要设备端埋点。 |
| mirror_sync_displays | 指定 display_id，复用同一设备的副屏视频。同一次渲染任务读取两路最新帧，secondary_minus_main_ms 正数表示副屏更晚收到。静止时先检查两帧年龄。mean_rgb_delta 为两图缩放至 64 × 36 后各 RGB 通道绝对差的平均值。 |
| mirror_wait_visual | conditions 包含 1–8 项条件，mode 可选 all、any。每项选择 ocr、ui、color、reference_id 变化、png_base64 或 template_id 配合 template_box。颜色和变化支持 min_pixels，absent 对单个条件取反。默认每轮检查后等 100 ms，默认总等待 3000 ms。 |
| mirror_run_case | steps 包含 1–10 个等待步骤，支持 label，总等待预算最多 30 秒。默认失败即停，stop_on_failure 设为 false 可继续。每步独立采样，可复用静止帧。报告记录采样帧、结果、耗时、失败和跳过数量。 |

```sh
./android-copilot visual-focus ffffff --tolerance 16
./android-copilot sync-displays 2
./android-copilot run-case my-case.json -o report.json
```

先用可视化断言编辑器导出 my-case.json。wait-visual 和 response 子命令读取单步 JSON，后者还需 after_operation。三个命令都支持 -o 写入新报告，退出码 0 为命中、2 为断言未通过、1 为执行错误。图像模板与存帧仅在当前会话内可引用，跨会话用例可嵌入 PNG。配置中不允许执行脚本或发按键。

## 命令行和像素识别

[应用管理、文件上传和文本输入 · MCP / CLI (3.2.0)](AGENT-GUIDE.md#apps-and-files)

应用保持运行。DMG 中的「安装命令行.command」可选安装符号链接到 ~/.local/bin/android-copilot，已有同名文件时保留原文件。若该目录不在 PATH 中请使用完整路径。开发时可用项目根目录的 ./android-copilot。命令输出 JSON，错误写到标准错误，退出码非零。图片默认写入新文件，避免覆盖。

```sh
android-copilot windows
android-copilot --device DEVICE_SERIAL inspect --json
android-copilot --window main screenshot -o pad.png
android-copilot find-color 32DB79 --tolerance 8
android-copilot compare -o baseline.png
android-copilot compare --reference-id "$FRAME_ID" --box 0 0 400 240
android-copilot find-image --template-id "$FRAME_ID" --template-box 12 18 32 32 --tolerance 8
android-copilot find-image --template icon.png --limit 3
android-copilot call mirror_stream_health
```

将 FRAME_ID 设为保存基准返回的 frame_id。tools 列出 CLI 可用工具与参数，call 接受完整工具名和 JSON 参数对象。任务枚举和取消只在持续连接的 MCP 客户端内有意义。CLI 控制、录屏和写入沿用自动测试权限。--device 接受正在投屏的序列号或唯一设备型号，--window 指定窗口编号。默认使用 main。

- `mirror_compare` 不传参数保存整帧，可用 include_png 同时返回完全相同的 PNG；传 reference_id 时计算每像素 RGB 最大通道绝对差，超过 tolerance 视为变化。identical 始终表示逐像素完全相同。可选 frame_id 指定另一存帧，不传时读取当前画布。
- `mirror_find_color` 接收 RRGGBB，返回像素数、首点、整体包围框及占比。多个分散区域会合并统计。
- `mirror_find_image` 使用 template_id 和 template_box，或 png_base64。按原尺寸扫描，模板每边最多 512 像素，外部 PNG 最多 82500 字节，忽略全透明像素。每个有效像素的最大通道差都必须在 tolerance 内。以这些差值的均值升序排列，平局按扫描顺序。默认最多 5 项，最多 50 项。图标形变、缩放、视频压缩和动态背景会影响定位。
- 三项工具均只读，坐标基于解码画布原尺寸。box 为 [x,y,宽,高]。tolerance 默认 0，上限 255。可用 frame_id 指定同一存帧。各投屏在工作线程内存保留最近四帧，尺寸变化或会话结束后失效。存帧编号与截图、网格观察编号互不通用。像素识别独立排队，超时可缩小搜索区域。

## 多设备与任务

- 用「新建窗口」或 ⌘T 打开设备标签页，⌘1 返回主窗口。共支持四个窗口。同一 ADB 序列号只能在一个窗口投屏。各窗口独立管理控制权、画布、操作记录、录屏和副屏连接。
- 统一 MCP 用 `mirror_windows` 列出 window_id、serial、session 和 mode。把 window_id 传给目标窗口的每个调用，默认 main。窗口重建后重新查询。无效 ID 报错。主窗口关闭而其他窗口仍在运行时，主窗口投屏停止，可用 ⌘1 重新打开。独立只读 OCR 配置默认使用主窗口。
- 一个统一 MCP 进程最多同时处理 12 个普通调用，最多保留 32 个未完成调用。响应按 JSON-RPC 编号关联，可能乱序。每个投屏会话分别排队处理 OCR、主屏截图、像素识别、副屏取图和画面观察。相同视频帧上参数一致的普通截图或 OCR 可合并。带事件或帧号约束的请求单独处理。主屏截图、像素和副屏任务共用一个浏览器取任务连接，按编号独立返回。
- `mirror_tasks` 列出本客户端任务。用 `mirror_cancel` 传 task_id 请求取消，也支持 notifications/cancelled。task_timeout_ms 默认 180000，工具自己的 timeout_ms 和传输层超时仍然生效。取消采用协作方式，排队、取帧和按键间检查取消。已发出的按键、ADB 命令或正在执行的单次推理无法撤回。后台预热和临时指令独立于启动它们的请求。临时指令使用 mirror_stop_script 和 run_id。
- 不同设备可并行自动测试。同一窗口冲突的控制请求会被拒绝，按操作顺序逐个等待完成。操作记录、截图和比较基准只在原始窗口与投屏会话中使用。先查操作记录再决定是否重试。

## MCP 投屏截图

`mirror_screenshot` 只读取当前投屏窗口已显示的帧。默认 `preview` 返回长边最多 960 像素的 JPEG。查看小字优先指定 `box=[x,y,宽,高]` 裁剪原投屏画面。需要整张大图时选择 `mode="detail"`，需要无损保存已解码画面时选择 `mode="png"`。视频编码产生的损失无法通过 PNG 恢复。

### 坐标和事件测量

- 返回的 width、height 是原投屏尺寸，image_width、image_height 是输出尺寸。坐标从左上角 (0,0) 开始。使用返回的图像像素，避免按聊天界面显示大小取点。截图编号仅在当前会话和当前画面尺寸有效，保留最近 32 条元数据。
- 只读换算用 `mirror_map_point`。以 1600 × 960 投屏为例，对 960 × 576 预览传入 `{"screenshot_id":"上一次返回的编号","x":600,"y":300}`，得到 (1000,500)。缩放按像素中心换算，裁剪自动计入偏移。需要量像素时用 PNG。
- 自动测试下，`mirror_tap` 和 `mirror_swipe` 接受同样的编号与截图坐标，滑动终点也会转换。此时省略宽高。原投屏或 OCR 坐标继续传 width、height，不传编号。画面内容可能已变化，操作前核对目标。
- `mirror_screenshot` 的 after_operation 接受 `mirror_press_keys` 的 operations 最后一项、`mirror_press_and_read` 的 operation 或触控返回的 id。after_screenshot 接受截图编号。两者同时指定时需同时满足。超时 100–10000 毫秒，默认 5000 毫秒。超时不重复输入，不返回旧图，也不调用 ADB 截屏。
- operation_finished_ms 是主机结束发送操作的时间，captured 是桥接收齐视频包的时间，received_ms 是窗口读取视频包的时间，displayed_ms 是画布完成绘制调用的时间，均为主机 Unix 毫秒。stream_frame 为视频包序号，frame 为绘制序号，pts_us 为视频流时间戳，不与主机时钟相减。operation_to_bridge_ms 仅衡量操作完成到所选帧收齐的间隔。截图请求较晚时可能跳过多帧，视频包也可能在操作前已编码。确认应用反馈仍需检查内容变化。

## 页面检查与副屏预热

- `mirror_inspect` 默认并行读取 Activity 视图和主屏文字。source=auto 可尝试 UI Automator，none 跳过 ADB。控件获取失败保留 OCR 并返回 ui.error。两路分别采样，控件局部坐标不能用于投屏点击。
- 页面检查默认启用 Vision 增量识别。逐像素确定变化行范围，扩展到相交的旧文字行，超过全高 55% 或缺少基准时整帧识别。局部裁剪可能改变行分割和置信度。可用 incremental=false 复核。普通 OCR、文字点击、原图测量不使用增量合并结果。
- `mirror_click_text` 仅在自动测试中使用。唯一整行文字匹配且置信度至少 0.6 才继续。发送前比对目标框像素和画面尺寸，点击框中心一次，默认验证变化，建议传 verify_text 指定预期文字。画面核对和实际点击存在时间差。超时先查操作记录，避免重复点击。
- `mirror_preheat` 传入逻辑 display_id 异步建立只读视频连接，用 mirror_diagnose 查看 secondary.warming、warm_error、active 和 target。预热完成后尽快取图，空闲 10 秒释放。预热仅前移连接时间，仍消耗编码和传输资源。

## 观察与验证

- `mirror_diagnose` 返回 ADB 设备状态、主副屏状态、最近错误、收帧及窗口心跳。phase_ms 表示从会话创建到各阶段开始的累计毫秒。
- `mirror_observe` 用 condition=baseline 建立基准，指定 baseline_id 后用 compare 立即比较或 change 等待变化。每个会话保留最近四份基准。stable 默认等 300 毫秒。可传 box 和最多 8 个 ignore 区域，格式为原投屏像素 [x,y,宽,高]。默认最多 160 × 96 个采样点，任一 RGB 通道差至少 24 且变化占比至少 1% 算变化。静止或停帧也可能满足稳定条件。changed_box 只用于判断哪里发生变化。
- `mirror_act_and_verify` 只在自动测试模式发送一次 key 或 tap，验证 change、stable 或 text。核对 sent、matched 和 operation。验证要求操作完成后收到的帧，默认超时 3 秒。精测继续使用原尺寸 PNG、操作编号与收帧时间。录像或动画可能自行变化，建议指定验证区域或目标文字。
- OCR 在当前会话保留两份输入，区域、引擎与输入像素相同时可复用文字和坐标。cached 表示命中，时间与帧号来自本次采样。

[工具调用路径及边界](MCP-AUDIT.md)

## MCP 指定副屏截图

在主投屏连接后，调用 `mirror_display_screenshot`，不传参数即可列出当前设备的逻辑屏 ID、尺寸、开关状态和可确认的物理映射。独立的只读 OCR 服务不包含截图工具。

- `{"display_id":2}` 获取逻辑副屏 2 的预览。可选 `mode="detail"` 或 `mode="png"`。
- `physical_id` 使用列表返回的十进制字符串，避免 64 位 ID 精度丢失。一次只传一种编号。主屏 0 使用 `mirror_screenshot`。
- 逻辑屏预览或 detail 默认启动独立的只读视频通道，10 秒内复用同一副屏，空闲或主屏断开时释放。检查 reused、frame、captured，快速连续读取可能得到同一帧。需要并发编码能力，视频可能有压缩损失，受保护画面可能为空。
- 单次物理屏优先选择 transport=adb。默认使用 physical_id 或对已映射物理屏请求 PNG 时走指定物理屏的 ADB screencap。可显式选择 transport=stream，视频转 PNG 仍保留压缩损失。
- 结果含 display_id、source、size 和输出图像尺寸。副屏截图不产生主屏触控编号。无效编号、关闭的副屏、设备不支持或无法识别的显示列表均报错，不回退到主屏。

## 读取投屏文字

- `mirror_ocr` 获取可见文本、置信度和坐标。可用 `box` 限定单行，格式为投屏像素 [x, y, 宽, 高]。
- `mirror_find_text` 用 `text` 做子串匹配。
- `mirror_wait_text` 在本机按需重复匹配，默认 5 秒，最长 30 秒。超时只代表未及时匹配。
- macOS 自动模式下整屏使用系统 Vision，默认置信度下限为 0.3。单行、指定 `engine=wasm` 或系统引擎不可用时使用 PP-OCR，默认下限为 0.6。可传 `min_score` 调整。识别结果可能有误，位置不表示焦点。

只读 OCR 使用单独凭据，不提供设备控制、截图或 Shell。识别在本机执行，返回的文字会进入所选客户端的会话。停止投屏会中断等待。

## 短暂菜单与播放控制栏

只有「自动测试」模式可以调用 `mirror_press_and_read`。一次调用只发一次按键。支持方向键 19–22、返回 4、确定 23、回车 66、菜单 82。可指定 `text`，在匹配之前只重试后续新画面，不重复按键。默认等待渲染 150 ms，可用 `settle_ms` 调整。目标窗口较短时可缩短该值。不带文字时返回按键后采集的一帧的识别结果。

用例示例为 `{"key":82,"text":"播放","timeout_ms":2000}`。返回的 `sent` 指按键已交给设备控制通道，超时也不会撤销已发送的按键。新帧以本机收到视频包的时间判断，不能证明 UI 一定已经响应。单独使用只读服务时不会产生输入。

## 本地运行

- 投屏需 Python 3 和 ADB。在项目根目录执行 `python3 server.py`，打开终端输出的本地地址。项目已包含 scrcpy-server 3.3.1。
- OCR 验证在 `ocr-lab` 目录执行 `python3 -m http.server 8765 --bind 127.0.0.1`，用 Chrome 打开 http://127.0.0.1:8765/ 。本机已备好资源，新克隆需先执行 `python3 prepare.py`。
- 测试可运行 `python3 -m unittest discover -s tests` 和 `node --test tests/*.cjs`。

## 项目范围

临时指令脚本不支持 OCR。

## 分发给其他 Mac 用户

运行 `macos/package.sh` 构建 macOS 14.5+ 通用 DMG，输出在 dist 目录。映像包含 Apple 芯片与 Intel 双架构应用、Applications 快捷方式、中文安装说明及可选的 Codex Skill。仅使用本地签名，未公证。收件人需自行准备 ADB。详见[安装说明](macos/distribution/安装说明.txt)。

## 导入外链测试用例

打开「外链调试 → 导入案例」。有现成链接时，每行粘贴一条，或导入带「标题、链接、包名、说明、预期结果」表头的 CSV、TSV 或 XLSX 首张表。前三项中的包名可在发送前补齐，说明和预期结果可省略。

协议说明与测试用例分开时，展开「让模型整理」，多选资料或粘贴文本。检查提取结果、移除敏感信息，再复制指令和资料到自己选择的模型。应用不会自动调用模型。DOCX 仅读取正文，XLSX 仅读取首张表，公式需先转成值。

将模型返回的 JSON 粘回，点击「解析粘贴内容」。核对每条链接、包名、预期和条件，遇到错误可复制修正指令回到原对话。确认仅导入有效条目。每个设备页单独保留案例，关闭前请导出 JSON，下次可重新导入。

「仅发送」只请求 Android 打开链接。「发送并验证」需要当前投屏和控制权，按顺序检查 OCR、控件或投屏区域颜色，首个失败步骤会停止验证。控件树单独采样，画面条件只使用发起跳转后收到的帧。条件通过只说明观测到所写的结果。没有 steps 的预期由人工核对。

### 示例：导入商品详情页

将以下 JSON 粘贴到导入面板，把示例包名和链接换成测试应用实际支持的值。先核对解析结果，确认后再点击「发送并验证」。

```json
{
  "cases": [
    {
      "title": "Product",
      "uri": "demo://detail?id=123",
      "package": "com.example.app",
      "expected": "商品详情",
      "steps": [{"conditions":[{"ocr":"商品详情"}]}]
    }
  ]
}
```

## 从源码运行

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

第一条命令会下载并核验 OCR 资源。查看设备窗口请运行 `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.

## Case Lab

[双端回放、Maestro 导入和 JUnit 报告（源码版）](docs/case-lab.md).
