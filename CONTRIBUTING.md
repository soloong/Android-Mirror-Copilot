# Development · 开发与贡献

Use synthetic devices and generic example links. Do not commit credentials, device data, company materials, screenshots, generated runtime caches or code without redistribution rights. Explain changes to permission boundaries and test failure paths. Keep CLI and MCP names compatible.

GUI events reach server.py. MCP and the CLI share tool_catalog.py and mirror_mcp.py. access_policy.py scopes grants and filters reports. device_lease.py coordinates same-user processes. frame_bus.py schedules image reads. Device input, diagnostics and video follow separate paths. Keep device I/O out of shared locks when possible.

```sh
python3 -B -m unittest discover -s tests
node --test tests/*.cjs
python3 -B bench/soak.py --seconds 180
python3 -B portable/source.py
python3 -B portable/sbom.py
```

Use Python 3.12 and Node 22 for development. The offline stress test measures Python allocations after warm-up across four synthetic windows. For an overnight run set --seconds 28800. Test hardware decoding, recording, recovery and native memory separately. For a real-device test use a spare device and explicit authorization.

新增文件需逐项审查并加入 portable/source-files.txt，按 LC_ALL=C 排序。CI 比对 Git 追踪文件和清单。发布前通过环境变量 MIRROR_FORBIDDEN_TERMS 逐行提供本地私有标记，禁止将标记写入源码或 CI 日志。源码包只允许清单文件。先运行 python3 ocr-lab/prepare.py，再用 python3 portable/build.py 构建便携包，可附加 windows-x64 或 linux-x64。macOS 运行 macos/package.sh。用 python3 portable/audit.py 加 ZIP 路径或只读挂载目录复核。发布前人工复查许可证、构建输入、署名及数据来源。

[权限与回归](MCP-AUDIT.md) · [安全反馈](SECURITY.md) · [依赖](THIRD_PARTY.md)
