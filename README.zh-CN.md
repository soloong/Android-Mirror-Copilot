# Mirror Copilot for Android

[English](README.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md)

在电脑上投屏 Android 手机、平板或电视，直接读取画面文字、检查焦点并运行视觉断言。桌面应用无需模型账号，CLI 和 MCP 可以复用同一个投屏会话。

## 下载安装包 · [v2.5.0](https://github.com/soloong/Android-Mirror-Copilot/releases/tag/v2.5.0)

| 安装包 | 启动方式 |
| --- | --- |
| [macOS 14.5+ · Apple Silicon / Intel · DMG](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-macOS-universal.dmg) | 拖入「应用程序」 |
| [Windows x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-windows-x64.zip) | `Start.cmd` |
| [Linux x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-linux-x64.zip) | `sh Start.sh` |
| [通用便携版 · Python 3.9+](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-portable.zip) | `Start.cmd` / `Start.command` / `sh Start.sh` |

[SHA-256](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SHA256SUMS-2.5.0.txt) · [SBOM](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SBOM-2.5.0.cdx.json)

macOS 版使用本地临时签名，未经 Apple 公证。Windows 和 Linux 版尚处于试用阶段。ZIP 需要完整解压。通用便携版另需 Python 3.9 或以上版本，便携版需使用支持 H.264 WebCodecs 的 Chrome 或 Edge。

## 快速开始

1. 安装 Android SDK Platform-Tools。已有 Android SDK 时通常可自动找到 ADB。各平台专用包内置 Python 和 scrcpy 服务端。
2. 打开设备的 USB 调试，连接电脑，核对指纹后允许调试。
3. 选择设备，点击「启动投屏」。点击「识别文字」读取当前画面，或用「可视化断言」创建测试。

从顶部工具栏或首次引导中选择语言。默认英文，切换后自动保存。界面语言不改变内置中文 OCR 模型和普通话语音指令。

## 权限与隐私

「观看模式」禁止新输入。仅向可信客户端开启「自动测试」。录屏、ADB Shell 和指定的本机 Python 脚本需逐项授权，每次最长 15 分钟。分享前请检查截图和工具输出。

## 从源码运行

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

第一条命令会下载并核验 OCR 资源。查看设备窗口请运行 `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.
