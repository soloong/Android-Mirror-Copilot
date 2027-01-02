Windows: double-click Mirror Copilot.cmd. Linux: open Mirror Copilot.desktop and choose Allow Launching if prompted. Keep all files together.
Windows 双击 Mirror Copilot.cmd，Linux 双击 Mirror Copilot.desktop，按桌面环境提示允许启动。完整解压并保留目录结构。
Legacy commands / 原有命令：Start.cmd · sh Start.sh · ./Start.command

Mirror Copilot for Android 3.2.0

Extract the entire archive. Launch Start.cmd on Windows, Start.sh on Linux or Start.command on macOS. The generic package requires Python 3.9+. Use Chrome or Edge with H.264 support.
Install Android SDK Platform-Tools (ADB) separately. Choose a language from the toolbar or setup guide.
English · 简体中文 · 日本語 · 한국어 · Deutsch · Français · Español
https://github.com/soloong/Android-Mirror-Copilot

Mirror Copilot for Android 3.2.0 · 便携版

完整解压后启动。首次启动会提示环境设置，推荐使用 Platform-Tools 36.0.0、Python 3.12.15 和 scrcpy 3.3.1。
图形环境面板使用 tkinter。保存后重启应用生效，配置在 ~/.android-web-mirror/portable-paths.json，可删除此文件恢复默认。
点击「接入与授权」查看可选项。点击「帮助」查看隐私政策、MIT 许可和第三方致谢。用「新建窗口」管理设备。
Windows 双击 Start.cmd，macOS 双击 Start.command，Linux 运行 sh Start.sh。
Windows x64 与 Linux x64 专用包已内置 Python。通用便携包需自行准备 Python 3.9 或更新版本。
请准备Android Platform-Tools 的 adb、支持 WebCodecs H.264 的 Chrome 或 Edge。
adb 可放入本目录的 platform-tools 文件夹，也可使用 Android SDK 或 PATH。无需安装 AI 客户端、scrcpy 客户端或下载 OCR 模型。
本版使用独立浏览器窗口和 WASM OCR。Windows 与 Linux 尚未实机验证。macOS 推荐原生 DMG。

选择设备后启动投屏，右侧点击「可视化断言」，直接通过主屏快照添加 OCR、控件树和图像条件。
要从脚本运行，先将自己的断言另存为 case.json，再在本目录用 python3 android-copilot run-case case.json -o report.json，Windows 将 python3 换成 py -3。
在「诊断与操作记录 → AI 客户端 · MCP」选择客户端和权限，自检后复制配置。默认精简只读，详见 AGENT-GUIDE.md。启动器使用本机统一 MCP 连接，避免和原生版同时运行。
关闭窗口退出服务。投屏和自动化权限按窗口隔离。录屏文件在用户目录的 Movies 中。
第三方组件含 scrcpy-server、PaddleOCR PP-OCRv4、ONNX Runtime Web，许可见 vendor。


局域网连接
点「发现设备」查看 ADB 服务和本机邻居缓存。未验证地址不代表已开启 ADB，缓存也可能缺少在线设备。
可手动输入局域网 IPv4 地址，端口留空使用 5555。连接成功后自动选中，点「启动投屏」。
已连接地址保存在本机，后续可点「重连」。前往其他网络时，请先确认历史地址仍对应目标设备。
