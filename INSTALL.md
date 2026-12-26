# 安装、升级与卸载 · Install, upgrade and remove

## 安装

- 源码启动见 [README](README.md)。源码包不含 OCR 下载缓存。仅从可信来源取得构建产物，核对发布方给出的 SHA-256。当前 macOS 测试包使用本地临时签名，未公证。遇到系统拦截时可从已审查的源码构建。
- macOS 14.5 及以上可将应用放入个人「应用程序」。若安装命令行工具，在已挂载的磁盘镜像内打开「安装命令行.command」。调用名为 android-copilot。
- Windows x64 和 Linux x64 请先完整解压各自的包，再启动 Start.cmd 或 Start.sh。通用包另需 Python 3.9+，环境设置需 tkinter。准备 Chrome 或 Edge 并确认支持 H.264 WebCodecs。
- 首次启动先选 ADB。推荐 Platform-Tools 36.0.0，内置服务端为 scrcpy 3.3.1。专用发行包使用 Python 3.12.15。自定义路径仅在确认工具来源后填写。CLI、MCP 和系统授权可跳过。

## 升级和迁移

1. 结束录屏和分享，退出旧版。保留旧应用或整个便携目录以便回退。不要将新版文件混入旧目录。
2. 2.3 到 2.4 使用相同应用标识 org.mirrorcopilot.desktop 和环境键。在相同位置替换应用即可沿用路径。便携版沿用 ~/.android-web-mirror/portable-paths.json 中的 adb、python、scrcpy 三项。旧路径无效时在「环境设置」恢复默认并重新检测。
3. 更早的应用标识请手动选择可信路径。不要迁移连接令牌、系统权限或会话授权。旧版录屏不移动。更换安装路径后重新配置 CLI 和 MCP，保留其他服务。打开客户端重新读取工具列表，用 android-copilot windows 检查窗口。
4. 必要时退出新版，将旧目录放回原处。切换版本时不要同时连接同一设备，旧版本无法识别新锁。

## 卸载

退出程序，从客户端移除本应用的 MCP 配置和可选 Skill。核对 ~/.local/bin/android-copilot 的链接目标，仅移除指向此应用的链接。将应用或解压目录移入废纸篓。配置和媒体默认保留。按 [隐私说明](PRIVACY.md) 逐项清理，Android 开发者选项可撤销电脑调试授权。不要删除其他工具共用的 ADB 或 Python。

## English

Install the app in your Applications folder or extract a complete portable package. Select ADB in environment settings. End recording and quit before upgrades. Back up the old directory and replace it at the same path. Versions 2.3 and 2.4 reuse environment paths. Re-enter trusted paths for earlier versions. Never migrate tokens. Refresh CLI and MCP paths if moved. To uninstall, quit, remove this app's client entries and CLI symlink, then trash the app. Preferences and recordings remain until you remove them.
