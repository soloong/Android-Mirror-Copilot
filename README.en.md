# Mirror Copilot for Android

[中文](README.md) · [Agent setup](AGENT-GUIDE.md) · [Development](CONTRIBUTING.md) · [Security](SECURITY.md)

Inspect an Android phone, tablet or TV over USB or wireless ADB. Use the desktop UI to mirror the screen, read text locally, inspect focus, compare frames and run visual checks. The CLI and MCP clients can reuse the same live session. You can use the desktop UI without an AI account.

## Start from source

Install Android SDK Platform-Tools and Python 3.9 or later. Run the following from the project root. The first step downloads pinned OCR assets and checks their hashes.

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

Use Chrome or Edge with H.264 WebCodecs support for the portable version. The native macOS build requires macOS 14.5 or newer and Xcode command line tools. Run `macos/build.sh` and open the app in `dist`. Windows and Linux desktop packages are experimental. The current UI is in Chinese.

Enable USB debugging on a test device and verify the host prompt. Select a device, click **启动投屏** to start, then **识别文字** to read the visible text. Use **观看模式** to prevent new control actions. **自动测试** allows authorized automation clients to send input. Recording, arbitrary ADB Shell and a preselected host Python script need separate, temporary approval under **操作授权**. Never enable these for an untrusted client.

Run `./android-copilot windows` to list sessions. The MCP service is named `android_copilot`. Use the read-only profile for screen inspection. Inspect data before sharing it with remote clients. [Install, update and remove](INSTALL.md) · [Privacy](PRIVACY.md).

Original contributions are covered by the [MIT license](LICENSE). [Third-party software](THIRD_PARTY.md) retains its own terms. Android is a trademark of Google LLC. This project is independent of Google and Microsoft.
