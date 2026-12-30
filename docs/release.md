Android automation for AI agents over MCP and CLI. Share a local scrcpy stream for OCR, focus checks and authorized input on phones, tablets and TVs. See [client setup and verification](https://github.com/soloong/Android-Mirror-Copilot#clients).

- Compare Lite and Full profiles in seven languages. MCPB and Lite remain read-only. Full stdio requires Automation for input and separate temporary grants for sensitive operations.
- Follow a simulated Save action from OCR to tap and verification. See the [MCP reference](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/tools.md), [CLI examples](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/cli.md) and [troubleshooting](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/troubleshooting.md).
- Existing CLI names, settings, server IDs and permissions remain compatible. Keep the desktop app running and start mirroring before invoking device tools.

## Platform support

| macOS 14.5+ | Windows x64 | Linux x64 |
| --- | --- | --- |
| DMG → Applications · ad hoc signed, not notarized | Extract ZIP → `Start.cmd` · experimental | Extract ZIP → `sh Start.sh` · experimental |

Use current Android SDK Platform-Tools (recommended 36.0.0, ADB 1.0.41). The OS packages bundle Python and scrcpy-server. The generic ZIP needs Python 3.9+. Node.js 18+ is for MCPB only.
