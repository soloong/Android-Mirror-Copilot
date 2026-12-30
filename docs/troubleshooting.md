# Troubleshooting

| Symptom | Check | Recovery |
| --- | --- | --- |
| No device or unauthorized | Run `adb devices -l` and check the ADB path in Environment settings. | Unlock the device. Enable USB debugging, use a data cable and accept the computer fingerprint only if it matches. |
| Black preview | Check the lock screen, stream health and a non-protected screen. | Wake the device and retry mirroring. Respect protected content. Check H.264 WebCodecs support in Chrome or Edge for portable builds. |
| Stale window or coordinates | Compare `mirror_windows` and `mirror_status` with the intended device. | Re-select the returned ID and discard old screenshot, operation and frame IDs after reconnecting or rotating. |
| Input blocked or another owner | Check the active window and mode. In Full, inspect `current.grants`. | Ask the operator to release control. Select Automation manually for approved actions. Recheck the state before sending another command. |
| Device disconnected | Check cable, wireless pairing, current address and debugging port. | Reconnect in the desktop app, restart mirroring and refresh the tool list and window ID. |
| Security prompt | Check the release source and SHA-256. macOS builds are not notarized. | Follow local administrator policy. Do not disable system protections. |
| Port busy or session conflict | Check for another desktop instance or a window using that device. | Reuse its active session or close the conflicting window after saving work. Copy the current config from the running app. Do not expose the port externally. |
| Agent sees no control tools | Check whether it loaded MCPB, Lite or the OCR profile. | For trusted clients choose Full stdio, reload, call `mirror_capabilities` and check mode. HTTP remains read-only. |
| Click sent but no match | Check the recorded operation and current page, including off-screen or duplicate labels. | Verify the underlying state before retrying. Use a smaller OCR region or a stable resource ID. |
