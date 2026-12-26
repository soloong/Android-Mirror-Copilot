# Mirror Copilot for Android

**English** · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md)

Mirror your Android phone, tablet or TV on your computer. Read on-screen text locally, check focus and run visual tests against live frames. The desktop app works without an AI account. CLI and MCP clients can share the same session.

## Downloads · [v2.5.0](https://github.com/soloong/Android-Mirror-Copilot/releases/tag/v2.5.0)

| Package | Launch |
| --- | --- |
| [macOS 14.5+ · Apple Silicon / Intel · DMG](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-macOS-universal.dmg) | Copy the app to Applications |
| [Windows x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-windows-x64.zip) | `Start.cmd` |
| [Linux x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-linux-x64.zip) | `sh Start.sh` |
| [Universal ZIP · Python 3.9+](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-portable.zip) | `Start.cmd` / `Start.command` / `sh Start.sh` |

[SHA-256](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SHA256SUMS-2.5.0.txt) · [SBOM](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SBOM-2.5.0.cdx.json)

The macOS build is ad hoc signed and not notarized. Windows and Linux packages are experimental. Extract ZIP files completely. The universal ZIP requires Python 3.9 or later. Portable editions use Chrome or Edge with H.264 WebCodecs.

## Quick start

1. Install Android SDK Platform-Tools. The app can find ADB in an existing Android SDK. Python and scrcpy are bundled in the platform packages.
2. Enable USB debugging on your device, connect it and verify the host fingerprint before allowing access.
3. Choose a device and click **Start mirroring**. Use **Read text** for OCR or **Visual assertions** to create a test.

Choose a language in the toolbar or setup guide. English is the default. The app remembers your choice. The bundled OCR model and voice commands still target Chinese.

## Access and privacy

**View only** blocks new input. Only enable **Automation** for trusted clients. Recording, ADB Shell and a preselected host Python script require separate permissions lasting up to 15 minutes. Check screenshots and tool output before sharing them.

## Run from source

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

The first command downloads and verifies the OCR assets. To list active windows, run `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.
