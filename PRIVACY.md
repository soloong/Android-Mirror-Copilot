# 数据与隐私 · Privacy

投屏和 OCR 默认在本机处理。连接设备会读取序列号，设备发现可读取局域网邻居缓存和 ADB 服务。诊断环形队列每个窗口最多保留 1,500 条操作。日志标记可以写入设备。手动开启的共享、系统语音和外部模型由相应服务处理，接入客户端可收到画面、文字、设备信息或命令结果。

- 诊断、视觉分析及断言报告下载默认只保留选定字段。外链案例导出与模型整理指令会遮盖常见凭据，不能可靠识别所有自然语言、嵌套编码、业务 ID 或图片。请人工复核。直接复制完整链接、断言用例、截图、录像、实时日志、CLI 标准输出与 MCP 返回值仍可能包含原始数据。
- 本机 ~/.android-web-mirror/ 下的 lan-history.json 保存连接历史，portable-paths.json 保存自选路径，device-locks 保存设备标识摘要文件。锁由操作系统持有，退出后自动释放。~/.android-mirror-ocr/ 和旧版桥接目录可能含访问凭据。退出所有实例后再清理，避免影响其他应用。
- macOS 偏好保存在 org.mirrorcopilot.desktop。录屏默认位于 ~/Movies/Mirror Copilot for Android/。导出的文件、浏览器下载、剪贴板和客户端聊天记录需分别清理。关闭本地 HTTP、撤销系统权限或移除客户端配置可减少后续访问。

Mirroring and OCR run locally by default. Authorized external clients can receive sensitive content. Review all exports before sharing. Raw links, saved test plans, images, CLI output and client replies can contain personal data. Quit all instances before removing local data. Contact the distributor for privacy questions.

本机文件传输授权允许完整客户端在有效期内读取本机普通文件并传至设备。仅对可信客户端开启，用后撤销。输入文字可能替换设备剪贴板。操作记录不保存输入内容和本机源路径，客户端历史或终端命令仍可能保留这些信息。

The Local files grant allows full clients to read regular files on this computer and transfer them to the device. Revoke it after use. Text input may replace the device clipboard. Shell history and external clients may retain paths and input text.

性能报告包含包名、组件名、进程与时间信息。本机归档默认关闭。启用后报告保存在 ~/MirrorCopilotReports/。Perfetto 可能记录其他进程和系统活动。请自行清理归档，分享前检查内容。

Performance reports include package, component, process and timing information. Local archiving is off by default. Opt-in archives under ~/MirrorCopilotReports/ may include system-wide Perfetto data. Review before sharing and remove manually.

操作录制从当前投屏窗口的操作记录生成坐标和导航键用例。用例可能包含敏感的操作位置或手动添加的断言文字。回归报告保留用例标题、包名、机型、系统和应用版本、步骤序号、指标及结果。共享前请检查。

Operation capture uses the active window’s input history. Plans can reveal sensitive coordinates or manually added assertion text. Regression reports include case title, package, device model, OS and app versions, step numbers, measurements and results. Review before sharing.
