import Cocoa

private let translations: [String:[String:String]] = {
    let url = MirrorEnvironment.root.appendingPathComponent("web/messages.json")
    guard let data = try? Data(contentsOf:url) else { return [:] }
    return (try? JSONDecoder().decode([String:[String:String]].self, from:data)) ?? [:]
}()
private let languageFile = FileManager.default.homeDirectoryForCurrentUser
    .appendingPathComponent(".android-web-mirror/language")
let systemLanguage: String = {
    let primary = Locale.preferredLanguages.first?.lowercased().split(separator:"-").first.map(String.init) ?? "en"
    if primary == "zh" { return "zh-CN" }
    return ["en","ja","ko","de","fr","es"].contains(primary) ? primary : "en"
}()

func resolveLanguage(_ code: String) -> String {
    ["en","zh-CN","ja","ko","de","fr","es"].contains(code) ? code : systemLanguage
}
var displayLanguage = resolveLanguage((try? String(contentsOf:languageFile,encoding:.utf8))?
    .trimmingCharacters(in:.whitespacesAndNewlines) ?? "system")

func localized(_ source:String) -> String {
    let key = source.trimmingCharacters(in:.whitespacesAndNewlines)
    guard displayLanguage != "zh-CN",
          let translation = (translations[displayLanguage] ?? translations["en"])?[key] else { return source }
    return source.replacingOccurrences(of:key,with:translation)
}


struct MirrorEnvironment {
    static let root = Bundle.main.resourceURL!.appendingPathComponent("Mirror")
    static let keys = ["python", "adb", "scrcpy"]
    static let titles = ["Python 3", "ADB", "scrcpy"]
    static var defaults: [String] {
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        func find(_ paths: [String]) -> String {
            paths.first(where: FileManager.default.isExecutableFile(atPath:)) ?? ""
        }
        #if arch(arm64)
        let arch = "arm64"
        #else
        let arch = "x86_64"
        #endif
        let embedded = root.deletingLastPathComponent().appendingPathComponent("python-" + arch + "/bin/python3").path
        return [
            find([embedded, "/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"]),
            find([home + "/Library/Android/sdk/platform-tools/adb", "/opt/homebrew/bin/adb", "/usr/local/bin/adb"]),
            ""
        ]
    }
    var paths = keys.map { UserDefaults.standard.string(forKey: "mirror." + $0) ?? "" }
    var resolved: [String] {
        zip(paths, Self.defaults).map { value, fallback in
            value.isEmpty ? fallback : (value as NSString).expandingTildeInPath
        }
    }

    func process(check: Bool) throws -> Process {
        let values = resolved
        for index in 0...1 {
            guard values[index].hasPrefix("/"), FileManager.default.isExecutableFile(atPath: values[index]) else {
                throw NSError(domain: "Mirror", code: 1, userInfo: [NSLocalizedDescriptionKey:
                    localized("未找到 ") + Self.titles[index] + localized("，请选择可执行文件。")])
            }
        }
        var args = ["-E", "-s", "-B", "server.py", "--adb", values[1]]
        if !values[2].isEmpty { args += ["--scrcpy", values[2]] }
        args += check ? ["--check-environment"] : ["--no-publish-mcp", "--desktop-ocr"]
        let task = Process()
        task.executableURL = URL(fileURLWithPath: values[0])
        task.currentDirectoryURL = Self.root
        task.arguments = args
        return task
    }

    func validate() throws -> String {
        let task = try process(check: true)
        let pipe = Pipe()
        task.standardError = pipe
        task.standardOutput = pipe
        try task.run()
        DispatchQueue.global().asyncAfter(deadline: .now() + 12) {
            if task.isRunning { task.terminate() }
        }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        task.waitUntilExit()
        let output = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
        guard task.terminationStatus == 0, output.hasPrefix("OK ") else {
            throw NSError(domain: "Mirror", code: 2, userInfo: [NSLocalizedDescriptionKey:
                output.isEmpty ? localized("环境检查失败，请检查 Python 3 路径。") : String(output.suffix(320))])
        }
        return String(output.dropFirst(3))
    }

    func save() {
        for (key, value) in zip(Self.keys, paths) {
            UserDefaults.standard.set(value, forKey: "mirror." + key)
        }
    }
}

final class EnvironmentEditor: NSObject {
    private let fields = MirrorEnvironment.keys.map { _ in NSTextField() }
    private let modes = MirrorEnvironment.keys.map { _ in
        NSSegmentedControl(labels: [localized("默认"), localized("自己指定")], trackingMode: .selectOne, target: nil, action: nil)
    }
    private let summaries = MirrorEnvironment.keys.map { _ in NSTextField(labelWithString: "") }
    private let browsers = MirrorEnvironment.keys.map { _ in NSButton(title: localized("浏览…"), target: nil, action: nil) }
    private let note = NSTextField(wrappingLabelWithString: "")
    private let detected = MirrorEnvironment.defaults
    private let order = [1,0,2]

    @objc private func choose(_ button: NSButton) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = button.tag == 2
        panel.canChooseFiles = true
        panel.allowsMultipleSelection = false
        panel.title = localized("选择 ") + MirrorEnvironment.titles[button.tag]
        if panel.runModal() == .OK, let url = panel.url {
            fields[button.tag].stringValue = url.path
            updateHint()
        }
    }

    private func updateHint() {
        let missing = modes[1].selectedSegment == 0 && detected[1].isEmpty
        note.textColor = missing ? .systemOrange : .secondaryLabelColor
        note.stringValue = missing ? localized("未找到 ADB。请在 ADB 一行选「自己指定」，再浏览选择 platform-tools/adb。") :
            modes.allSatisfy({ $0.selectedSegment == 0 }) ? localized("使用默认配置，无需手动填写路径。") : localized("只需填写选择了「自己指定」的项目。请仅选择可信程序。")
    }

    @objc private func switchMode(_ sender: NSSegmentedControl) {
        let i = sender.tag
        let custom = sender.selectedSegment == 1
        fields[i].isHidden = !custom
        browsers[i].isHidden = !custom
        summaries[i].isHidden = custom
        if custom { fields[i].window?.makeFirstResponder(fields[i]) }
        updateHint()
    }

    @objc private func resetDefaults() {
        for mode in modes {
            mode.selectedSegment = 0
            switchMode(mode)
        }
    }

    private func selectedPaths() throws -> [String] {
        var paths = Array(repeating: "", count: fields.count)
        for i in order where modes[i].selectedSegment == 1 {
            let path = fields[i].stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !path.isEmpty else {
                throw NSError(domain: "Mirror", code: 3, userInfo: [NSLocalizedDescriptionKey:
                    localized("请指定 ") + MirrorEnvironment.titles[i] + localized(" 的路径，或切回「默认」。")])
            }
            paths[i] = path
        }
        return paths
    }

    func present(reason: String = "", onboarding: Bool = false) -> Bool {
        let alert = NSAlert()
        alert.window.appearance = NSAppearance(named: .darkAqua)
        alert.icon = NSImage(systemSymbolName:"slider.horizontal.3", accessibilityDescription:localized("环境设置"))
        alert.messageText = onboarding ? localized("欢迎使用 Mirror Copilot for Android · 设备环境") : localized("环境设置")
        alert.informativeText = localized("自定义路径均为可选项。投屏需要 ADB，默认自动查找。Python 和 scrcpy 优先使用内置版本。") +
            (onboarding ? localized("下一步的工具接入和授权也可以跳过。") : localized("更改配置并保存会停止投屏和录屏。"))
        let panel = NSView(frame: NSRect(x:0,y:0,width:650,height:284))
        let current = MirrorEnvironment()
        let bundled = detected[0].hasPrefix(MirrorEnvironment.root.deletingLastPathComponent().path + "/")
        let descriptions = [
            detected[0].isEmpty ? localized("未找到 Python，请指定路径") : (bundled ? localized("使用应用内置 Python") : localized("使用本机 Python")),
            detected[1].isEmpty ? localized("未找到 ADB，请指定路径") : localized("已自动找到 ADB"),
            localized("使用内置 scrcpy-server")
        ]
        let recommendations = [localized("推荐 Python 3.12.15"), localized("推荐 Platform-Tools 36.0.0 · ADB 1.0.41"), localized("推荐 scrcpy 3.3.1")]
        for (row,i) in order.enumerated() {
            let y = 249 - row * 76
            let title = MirrorEnvironment.titles[i]
            let label = NSTextField(labelWithString: title)
            label.frame = NSRect(x:0,y:y,width:76,height:23)
            label.font = .boldSystemFont(ofSize:14)
            let mode = modes[i]
            mode.frame = NSRect(x:78,y:y-2,width:194,height:29)
            mode.target = self
            mode.action = #selector(switchMode(_:))
            mode.setAccessibilityLabel(title + localized(" 路径来源"))
            mode.tag = i
            mode.selectedSegment = current.paths[i].isEmpty ? 0 : 1
            let summary = summaries[i]
            summary.frame = NSRect(x:283,y:y,width:305,height:23)
            summary.stringValue = descriptions[i]
            summary.toolTip = detected[i].isEmpty ? nil : detected[i]
            summary.textColor = detected[i].isEmpty && i != 2 ? .systemOrange : .labelColor
            let field = fields[i]
            field.frame = NSRect(x:283,y:y,width:232,height:25)
            field.placeholderString = i == 2 ? localized("安装目录或可执行文件") : localized("选择 ") + title + localized(" 可执行文件")
            field.stringValue = current.paths[i]
            field.cell?.isScrollable = true
            field.setAccessibilityLabel(title + localized(" 自定义路径"))
            let browse = browsers[i]
            browse.frame = NSRect(x:523,y:y-3,width:126,height:31)
            browse.tag = i
            browse.target = self
            browse.action = #selector(choose(_:))
            browse.setAccessibilityLabel(localized("选择 ") + title)
            let tip = NSTextField(labelWithString: recommendations[i])
            tip.frame = NSRect(x:81,y:y-27,width:462,height:20)
            tip.font = .systemFont(ofSize:12)
            tip.textColor = NSColor(srgbRed:0.65,green:0.8,blue:1,alpha:1)
            for view in [label,mode,summary,field,browse,tip] as [NSView] { panel.addSubview(view) }
            switchMode(mode)
        }
        note.frame = NSRect(x:0,y:0,width:434,height:54)
        if !reason.isEmpty { note.stringValue = reason; note.textColor = .systemOrange }
        panel.addSubview(note)
        let reset = NSButton(title:localized("全部用默认"),target:self,action:#selector(resetDefaults))
        reset.frame = NSRect(x:475,y:12,width:175,height:30)
        panel.addSubview(reset)
        alert.accessoryView = panel
        for title in [onboarding ? localized("验证并继续") : localized("保存并应用"), onboarding ? localized("沿用原配置") : localized("取消"), localized("检测环境")] {
            alert.addButton(withTitle: title)
        }
        while true {
            let choice = alert.runModal()
            if choice == .alertSecondButtonReturn || choice == .cancel { return false }
            do {
                var proposed = current
                proposed.paths = try selectedPaths()
                note.stringValue = localized("实际版本 · ") + (try proposed.validate())
                note.textColor = .systemGreen
                if choice == .alertFirstButtonReturn {
                    if proposed.paths == current.paths { return onboarding }
                    proposed.save()
                    return true
                }
            } catch {
                note.textColor = .systemOrange
                note.stringValue = error.localizedDescription
            }
        }
    }
}
