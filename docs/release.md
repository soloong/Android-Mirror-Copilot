**Test a slow connection without throttling your computer.** Route a test client through the local HTTP, HTTPS CONNECT or SOCKS5 proxy. Set upload speed, download speed and delay for that session. Only traffic sent through the proxy is affected. A separate temporary grant is required.

**Windows and Linux x64** · Extract the full ZIP. Double-click Mirror Copilot.cmd or Mirror Copilot.desktop and keep your existing scripts. Install ADB separately. On Linux, select Allow Launching if prompted.

Android testing for AI agents via MCP and CLI. Connect to the same live Android session from a desktop app, an agent or a script.

- Record navigation and gestures, review the generated plan, and replay up to 1,000 rounds within ten minutes. Compare 2–8 builds and use the result in a supervised agent workflow.
- Inspect the default process, sample HWUI frame counters and collect optional Perfetto traces. Desktop, Full MCP and CLI share one run per window. Export local HTML charts and JSON measurements. Automation and the Shell grant are required.
- See [client setup and verification](https://github.com/soloong/Android-Mirror-Copilot#clients) in seven languages. Full now offers 71 tools.
- The [official MCP Registry](https://registry.modelcontextprotocol.io/?q=android-mirror-copilot) distributes the read-only MCPB. Start desktop mirroring first. Lite provides eight read-only tools. Full stdio requires Automation and user authorization for input. Recording, Shell, local files and scripts retain separate grants.
- [MCP reference](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/tools.md) · [CLI examples](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/cli.md) · [Simulated demo](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/previews/agent.gif)

## Platform support

| macOS 14.5+ | Windows x64 | Linux x64 |
| --- | --- | --- |
| DMG → Applications · ad hoc signed, not notarized | Extract ZIP → `Start.cmd` · experimental | Extract ZIP → `sh Start.sh` · experimental |

Use current Android SDK Platform-Tools (recommended 36.0.0, ADB 1.0.41). The OS packages bundle Python and scrcpy-server. The generic ZIP needs Python 3.9+. Node.js 18+ is for MCPB only.
