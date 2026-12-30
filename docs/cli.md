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
                       {tools,windows,devices,status,diagnose,inspect,ocr,find,wait-text,click-text,list-apps,push-file,upload-file,install-apk,start-app,stop-app,uninstall-apk,clear-app-data,clean-apk,send-text,record,screenshot,find-color,find-image,compare,visual-focus,sync-displays,wait-visual,run-case,response,runtime,profile-start,profile-status,profile-stop,profile-report,case-record-start,case-record-stop,regression-start,regression-compare,call}
                       ...

Mirror Copilot for Android 3.0.0 · 复用桌面投屏。输出 JSON，截图默认写入新文件。

positional arguments:
  {tools,windows,devices,status,diagnose,inspect,ocr,find,wait-text,click-text,list-apps,push-file,upload-file,install-apk,start-app,stop-app,uninstall-apk,clear-app-data,clean-apk,send-text,record,screenshot,find-color,find-image,compare,visual-focus,sync-displays,wait-visual,run-case,response,runtime,profile-start,profile-status,profile-stop,profile-report,case-record-start,case-record-stop,regression-start,regression-compare,call}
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
    runtime             应用性能诊断，需要自动测试和 Shell 授权
    profile-start       应用性能诊断，需要自动测试和 Shell 授权
    regression-start    审查操作用例后回放，失败即停
    call                调用公开工具，例如 call mirror_stream_health

optional arguments:
  -h, --help            show this help message and exit
  --device DEVICE       设备序列号或唯一型号
  --window WINDOW       窗口编号，默认 main
  --json                紧凑 JSON
```

## Sources

[Bridge and device selection](../android-copilot#L11-L38) · [Commands and options](../android-copilot#L39-L120) · [Output, files and exit status](../android-copilot#L121-L186) · [Environment](../ocr_mcp.py#L14-L16) · [Tool fields](tools.md)

## Runtime profiling

In 2.10.0, mirror the device, switch to Automation and grant ADB Shell for that window. In the desktop diagnostics panel, open **Runtime & performance**. Enter the package of a running app. **Inspect now** takes one snapshot. **Start sampling** captures a series while you exercise the app. Save locally is optional. Enable it before entering a Perfetto duration. An existing 2.7.2 installation needs the new desktop service for these commands.

```sh
android-copilot runtime com.android.settings
android-copilot profile-start com.android.settings --seconds 15 --interval-s 2
# Substitute the run_id returned above. Wait for completed before exporting.
android-copilot profile-status RUN_ID
android-copilot profile-report RUN_ID --format html -o performance.html
android-copilot profile-report RUN_ID -o performance.json
```

Use `profile-stop RUN_ID` to interrupt a run. Add `--archive --trace-seconds 5` to profile-start only with permission to retain a system trace. Completed archives go to `~/MirrorCopilotReports/RUN_ID/` on the desktop. The trace can include unrelated process names. No automatic upload. Delete archives manually. Export before changing the session, starting another profile or revoking access. Each window keeps only its latest run.

Full MCP uses `mirror_runtime`, `mirror_profile_start`, `mirror_profile_status`, `mirror_profile_stop` and `mirror_profile_report`. Start with `{"package":"com.android.settings","seconds":15,"interval_s":2}`. For subsequent calls pass `{"run_id":"…"}`. Optional report format is `html` or `json`. Capture lasts 2–120 seconds at 1–10 second intervals. ADB work may extend the last interval. Optional trace_seconds is at most 15 seconds and cannot exceed the run. A trace requires archive=true. Install Perfetto trace_processor_shell on the desktop PATH or set MIRROR_TRACE_PROCESSOR to the trusted executable before starting the desktop process. Without it the raw trace remains available.

PSS/RSS use KiB. CPU uses /proc deltas when possible, with 100% per core, falling back to dumpsys cpuinfo. Sampling targets the default process named after the package. HWUI FPS includes idle time and may omit video and SurfaceView rendering. Jank comes from gfxinfo deltas. P95 covers recent frames, including pre-run history. A process change resets the baseline. Only newly observed am_anr and am_crash events in the bounded system event log are flagged. The first poll establishes a baseline. Detection time is approximate. Reports omit log messages, screenshots and input text. Perfetto uses a 32 MiB ring buffer. Captured complete thread spans can cover less than the requested duration.

## Regression

Version 3.0.0 adds operation capture, stability runs and comparisons to the desktop, Full MCP and CLI. Keep the chosen window mirrored in Automation with a live Shell grant. Lite and the Registry MCPB remain read-only. For the desktop, open **Runtime & performance → Record & replay**. Supply the target package above the recording controls. Capture only actions you intend to repeat.

1. Start recording. Use mirrored navigation buttons, short keyboard presses, taps or single-pointer swipes. Do not enter passwords or perform irreversible actions. The recorder reads the current window’s bounded operation history. It cannot see physical taps, multitouch or external ADB input. It represents a drag as a straight line and caps gaps at 10 seconds. Re-record interrupted, unsupported or expired sequences.
2. Generate the editable case. Review the coordinates, add a meaningful expected result and return to the same start screen. A generated plan alone does not establish correctness. An optional step-level `expect` uses the existing visual assertion schema for OCR, pixels or an independently sampled UI tree. An assertion on a static image may time out if there is no post-action video frame.
3. Confirm the plan and repeat count. Only the current foreground package is eligible. Coordinate-based cases require the original frame dimensions. Keep other inputs away during playback. Each window runs one measurement task at a time. Stop with **Stop sampling** or `profile-stop`. A sent input cannot be undone.
4. Export JSON before starting the next run. Choose that file as baseline after installing a candidate through an independently authorized workflow. Keep the package, model, SDK, steps, delays, expectations and repeat count identical. Reset application state yourself when necessary. Use the same physical device and conditions. The comparison checks the model and SDK, not a unique hardware ID.

Example for the Settings screen. Check your device's navigation behavior first.

```sh
android-copilot case-record-start com.android.settings
# Perform the intended actions in the mirrored window.
android-copilot case-record-stop -o settings.json
# Review the plan and add assertions before authorizing the following command.
android-copilot regression-start settings.json --rounds 3 --confirm
android-copilot profile-status RUN_ID
android-copilot profile-report RUN_ID -o baseline.json
# Run the approved candidate in the same starting state.
android-copilot regression-start settings.json --rounds 3 --baseline baseline.json --confirm
android-copilot profile-report NEW_ID -o candidate.json
android-copilot profile-report NEW_ID --format html -o candidate.html
android-copilot regression-compare baseline.json candidate.json
```

Example plan using an app-specific resource ID. Replace the package and target before use.

```json
{"title":"Focus on next item","package":"org.example.demo","steps":[
  {"action":"key","key":20,"delay_ms":400,"expect":{"conditions":[{"ui":"org.example.demo:id/next","focused":true}]}}
]}
```

The new Full tools are `mirror_case_record_start` (package), `mirror_case_record_stop` (no arguments), `mirror_regression_start` (plan, confirm, optional rounds, baseline and archive) and `mirror_regression_compare` (baselines). For MCP, send compact `report.baseline` objects, never computer paths. Compare two to eight reports against the first. A run accepts 1–100 steps, 1–1,000 rounds and a ten-minute replay budget. An in-flight device query can take longer to return. At the first failed check, focus mismatch, process change, observed ANR or crash, stop and inspect the report. There is no automatic retry. Launching a task successfully only returns a run ID. Check the terminal state and `regression.verdict`.

Performance rules use the larger of a relative and absolute increase. PSS and RSS use 10% or 8 MiB, thread count 15% or 4, CPU 25% or 10 percentage points, and jank 20% or 5 percentage points. Memory, CPU and threads use medians of at least three valid samples. Only CPU deltas are compared. Jank is weighted by rendered frame count with a minimum of 30 frames. Missing metrics are listed separately. A result within limits is a screening result, not proof of equivalence. Capture several runs for noisy workloads.
