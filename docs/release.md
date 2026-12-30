Android testing for AI agents via MCP and CLI. Connect to the same live Android session from a desktop app, an agent or a script.

- Select OpenCode or Qwen Code directly in the AI clients panel. Existing configurations still work.
- See [client setup and verification](https://github.com/soloong/Android-Mirror-Copilot#clients) in seven languages. The desktop panel now shows the correct Full tool count (57).
- The [official MCP Registry](https://registry.modelcontextprotocol.io/?q=android-mirror-copilot) distributes the read-only MCPB. Start desktop mirroring first. Lite provides eight read-only tools. Full stdio requires Automation and user authorization for input. Recording, Shell, local files and scripts retain separate grants.
- [MCP reference](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/tools.md) · [CLI examples](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/cli.md) · [Simulated demo](https://github.com/soloong/Android-Mirror-Copilot/blob/main/docs/previews/agent.gif)

## Platform support

| macOS 14.5+ | Windows x64 | Linux x64 |
| --- | --- | --- |
| DMG → Applications · ad hoc signed, not notarized | Extract ZIP → `Start.cmd` · experimental | Extract ZIP → `sh Start.sh` · experimental |

Use current Android SDK Platform-Tools (recommended 36.0.0, ADB 1.0.41). The OS packages bundle Python and scrcpy-server. The generic ZIP needs Python 3.9+. Node.js 18+ is for MCPB only.
