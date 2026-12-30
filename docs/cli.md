# Android Copilot CLI

Run `android-copilot` after registration or `./android-copilot` from a source checkout with Python 3.9+.
The CLI shares the running desktop session. It cannot start a new stream. Keep the desktop app open on the same computer and user account.

## Three tasks

1. List devices and windows. An ADB connection alone does not mean a stream is active.

```sh
android-copilot devices --json
android-copilot windows --json
```

2. In the desktop app select the device and click **Start mirroring**. Replace main with the window ID you just checked. Confirm a live stream and read text.

```sh
android-copilot --window main status
android-copilot --window main ocr --json
```

3. Save this read-only assertion as `case.json`. Open a page containing Save and use a fresh report filename.

```json
{"steps":[{"label":"Save is visible","timeout_ms":3000,"conditions":[{"ocr":"Save","exact":true}]}]}
```

```sh
android-copilot --window main run-case case.json -o report.json
```

For an authorized test account in Automation mode, the following **clicks once**. Check both `sent` and `matched`. On timeout inspect the current state before retrying.

```sh
android-copilot --window main click-text Save --verify-text Saved
```

## Output and exit codes

- stdout is JSON. `--json` selects compact encoding. Windows returns an array of window records. OCR returns an object with `lines`. Screenshots write a new file and return metadata. The report from `-o` contains selected metrics.
- 0 means the command returned normally. Inspect the actual fields, e.g. `{"sent":true,"matched":false}`. A timeout in a text search can still return 0.
- 1 indicates an execution error. Handled errors use JSON on stderr.
- 2 indicates an unmet plan for wait-visual, response or run-case. Invalid command-line syntax also exits 2 with argparse usage on stderr.
- Use either `--window` or `--device` before the command. The latter requires a unique serial or model and an active matching window.
- No environment variable is required. The user's home directory holds connection files under `.android-mirror-ocr`. Leave `ANDROID_MIRROR_SMOKE` unset outside isolated smoke tests. Never share connection files.

## Help

Snapshot of `android-copilot --help`. Use `android-copilot COMMAND --help` for argument details.

```text
usage: android-copilot [-h] [--device DEVICE | --window WINDOW] [--json]
                       {tools,windows,devices,status,diagnose,inspect,ocr,find,wait-text,click-text,list-apps,push-file,upload-file,install-apk,start-app,stop-app,uninstall-apk,clear-app-data,clean-apk,send-text,record,screenshot,find-color,find-image,compare,visual-focus,sync-displays,wait-visual,run-case,response,call}
                       ...

Mirror Copilot for Android 2.7.2 · 复用桌面投屏。输出 JSON，截图默认写入新文件。

positional arguments:
  {tools,windows,devices,status,diagnose,inspect,ocr,find,wait-text,click-text,list-apps,push-file,upload-file,install-apk,start-app,stop-app,uninstall-apk,clear-app-data,clean-apk,send-text,record,screenshot,find-color,find-image,compare,visual-focus,sync-displays,wait-visual,run-case,response,call}
    list-apps           列出当前用户的包名
    push-file (upload-file)
                        上传单个文件，目标目录以 / 结尾，默认 /sdcard/Download/
    install-apk         安装本机 APK，覆盖升级需 --replace
    start-app           start-app
    stop-app            stop-app
    uninstall-apk       卸载并删除数据
    clear-app-data (clean-apk)
                        删除应用全部数据，保留安装
    send-text           发送到已聚焦输入框，非 ASCII 默认覆盖设备剪贴板
    visual-focus        检测指定颜色的焦点框和控件
    sync-displays       主副屏时差和内容差异
    wait-visual         读取 JSON 文件，断言未通过时退出码为 2
    run-case            读取 JSON 文件，断言未通过时退出码为 2
    response            读取 JSON 文件，断言未通过时退出码为 2
    call                调用公开工具，例如 call mirror_stream_health

optional arguments:
  -h, --help            show this help message and exit
  --device DEVICE       设备序列号或唯一型号
  --window WINDOW       窗口编号，默认 main
  --json                紧凑 JSON
```

## Sources

[Bridge and device selection](../android-copilot#L11-L38) · [Commands and options](../android-copilot#L39-L115) · [Output, files and exit status](../android-copilot#L116-L161) · [Environment](../ocr_mcp.py#L14-L16) · [Tool fields](tools.md)
