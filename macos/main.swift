import Cocoa
import WebKit
import UniformTypeIdentifiers

final class MirrorApp: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate, WKScriptMessageHandler {
    private let voice = Voice()
    private var window: NSWindow!
    private var extra: [NSWindow:String] = [:]
    private var web: WKWebView!
    private var bridge = Process()
    private var origin: URL?
    private var stopping = false
    private var failed = false

    private func setupMenus() {
        let bar = NSMenu()
        let appMenu = NSMenu()
        bar.addItem(withTitle: "", action: nil, keyEquivalent: "").submenu = appMenu
        appMenu.addItem(withTitle: localized("关于 Mirror Copilot for Android"), action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(withTitle: localized("环境设置…"), action: #selector(editEnvironment), keyEquivalent: ",").target = self
        appMenu.addItem(withTitle: localized("隐藏 Mirror Copilot for Android"), action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(withTitle: localized("退出 Mirror Copilot for Android"), action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let edit = NSMenu(title: localized("编辑"))
        bar.addItem(withTitle: "", action: nil, keyEquivalent: "").submenu = edit
        for (name, action, key) in [(localized("撤销"),"undo:","z"), (localized("剪切"),"cut:","x"), (localized("复制"),"copy:","c"), (localized("粘贴"),"paste:","v"), (localized("全选"),"selectAll:","a")] {
            edit.addItem(withTitle: name, action: NSSelectorFromString(action), keyEquivalent: key)
        }
        let windows = NSMenu(title: localized("窗口"))
        bar.addItem(withTitle: "", action: nil, keyEquivalent: "").submenu = windows
        windows.addItem(withTitle: localized("新建窗口"), action: #selector(newDevice), keyEquivalent: "t").target = self
        windows.addItem(withTitle: localized("显示主窗口"), action: #selector(showMain), keyEquivalent: "1").target = self
        windows.addItem(withTitle: localized("最小化"), action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        windows.addItem(withTitle: localized("关闭"), action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        let help = NSMenu(title: localized("帮助"))
        bar.addItem(withTitle: "", action: nil, keyEquivalent: "").submenu = help
        for (index,title) in [localized("接入与授权…"),localized("功能速查"),localized("隐私政策"),localized("软件许可"),localized("第三方软件与致谢")].enumerated() {
            let item = help.addItem(withTitle: title, action: #selector(helpPage(_:)), keyEquivalent: "")
            item.tag = index
            item.target = self
        }
        NSApp.helpMenu = help
        NSApp.mainMenu = bar
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        setupMenus()

        web = makeView()
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1240, height: 780),
                          styleMask: [.titled,.closable,.miniaturizable,.resizable], backing: .buffered, defer: false)
        window.tabbingIdentifier = "MirrorCopilotDevices"
        window.tabbingMode = .preferred
        window.title = localized("Mirror Copilot for Android · 正在启动")
        window.appearance = NSAppearance(named: .darkAqua)
        window.minSize = NSSize(width: 880, height: 580)
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("WebMirrorMain")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        #if !SMOKE
        if !UserDefaults.standard.bool(forKey:"copilot.onboarded") {
            _ = EnvironmentEditor().present(onboarding:true)
            needsGuide = true

        }
        #endif
        startBridge()
    }

    private var needsGuide = false
    private var showLinks = CommandLine.arguments.contains("--links-panel")
    private var showEnvironment = CommandLine.arguments.contains("--environment")
    @objc private func helpPage(_ sender: NSMenuItem) {
        let page = ["connect","quick","privacy","license","credits"][sender.tag]
        let view = NSApp.keyWindow?.contentView as? WKWebView ?? web!
        view.callAsyncJavaScript("window.setupUI.open(page)",arguments:["page":page],in:nil,in:.page,completionHandler:nil)
    }

    private func installCLI(_ source: WKWebView) {
        let fm = FileManager.default
        let dir = fm.homeDirectoryForCurrentUser.appendingPathComponent(".local/bin")
        let link = dir.appendingPathComponent("android-copilot")
        let cli = MirrorEnvironment.root.appendingPathComponent("cli.command")
        var result = ""
        do {
            try fm.createDirectory(at:dir,withIntermediateDirectories:true)
            let existing = try? fm.destinationOfSymbolicLink(atPath:link.path)
            if existing == MirrorEnvironment.root.appendingPathComponent("android-copilot").path {
                source.callAsyncJavaScript("window.setupUI.notice(text)",arguments:["text":localized("CLI 已通过此应用注册，可直接使用 android-copilot windows。")],in:nil,in:.page,completionHandler:nil)
                return
            }
            if existing != cli.path {
                try fm.createSymbolicLink(at:link,withDestinationURL:cli)
            }
            result = localized("已注册到 ") + link.path + localized("。若终端找不到命令，请将 ~/.local/bin 加入 PATH。")
        } catch {
            result = localized("未改动已有文件，请检查 ~/.local/bin/android-copilot。 ") + error.localizedDescription
        }
        source.callAsyncJavaScript("window.setupUI.notice(text)",arguments:["text":result],in:nil,in:.page,completionHandler:nil)
    }

    private func makeView() -> WKWebView {
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "environment")
        config.preferences.inactiveSchedulingPolicy = .none
        config.userContentController.addScriptMessageHandler(ScreenOCR(), contentWorld: .page, name: "screenOCR")
        config.websiteDataStore = .nonPersistent()
        let view = WKWebView(frame: .zero, configuration: config)
        view.uiDelegate = self
        view.navigationDelegate = self
        view.underPageBackgroundColor = .windowBackgroundColor
        return view
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        guard frame.isMainFrame, let parent = webView.window else { completionHandler(nil); return }
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        // Each editor validates its own file after selection.
        panel.allowedContentTypes = [.json,.commaSeparatedText,.tabSeparatedText,.plainText] +
            ["xlsx","md","docx"].compactMap { UTType(filenameExtension:$0) }
        panel.beginSheetModal(for: parent) { result in
            completionHandler(result == .OK ? panel.urls : nil)
        }
    }

    @objc private func showMain() { window.makeKeyAndOrderFront(nil) }

    @objc private func newDevice() {
        guard let origin, !stopping else { return }
        web.callAsyncJavaScript("return (await api('/windows/open',{})).window_id",
                                arguments: [:], in: nil, in: .page) { [weak self] response in
            guard let self, !self.stopping, self.origin == origin else { return }
            guard case .success(let raw) = response, let id = raw as? String,
                  var parts = URLComponents(url: origin, resolvingAgainstBaseURL: false),
                  let token = parts.fragment?.split(separator: "&").first(where: { $0.hasPrefix("token=") })
            else {
                let alert = NSAlert()
                alert.messageText = localized("无法新建窗口，请检查连接或关闭多余窗口（最多四个）。")
                alert.runModal()
                return
            }
            parts.fragment = String(token) + "&window=" + id
            guard let url = parts.url else { return }
            let child = NSWindow(contentRect: self.window.frame, styleMask: self.window.styleMask,
                                 backing: .buffered, defer: false)
            let view = self.makeView()
            self.extra[child] = id
            child.delegate = self
            child.title = "Mirror Copilot for Android"
            child.appearance = self.window.appearance
            child.minSize = self.window.minSize
            child.isReleasedWhenClosed = false
            child.contentView = view
            child.tabbingIdentifier = self.window.tabbingIdentifier
            child.tabbingMode = .preferred
            let parent = self.window.isVisible ? self.window! : self.extra.keys.first(where:{ $0.isVisible }) ?? self.window!
            parent.addTabbedWindow(child, ordered: .above)
            child.makeKeyAndOrderFront(nil)
            view.load(URLRequest(url:url))
        }
    }

    func windowWillClose(_ notification: Notification) {
        guard let child = notification.object as? NSWindow else { return }
        if let view = child.contentView as? WKWebView { voice.cancel(view) }
        if child === window {
            if !extra.isEmpty { web.evaluateJavaScript("stop()") }
            return
        }
        guard let id = extra.removeValue(forKey: child) else { return }
        if let view = child.contentView as? WKWebView {
            view.navigationDelegate = nil
            view.uiDelegate = nil
            view.configuration.userContentController.removeScriptMessageHandler(forName: "environment")
            view.stopLoading()
        }
        child.contentView = nil
        if !stopping {
            web.callAsyncJavaScript("await api('/windows/close',{window_id:id})",
                                    arguments:["id":id], in:nil, in:.page, completionHandler:nil)
        }
    }

    private func fail(_ message: String) {
        guard !stopping, !failed else { return }
        failed = true
        #if SMOKE
        print("FAIL", message)
        #else
        if EnvironmentEditor().present(reason: message) {
            failed = false
            restartBridge()
            return
        }
        let alert = NSAlert()
        alert.messageText = localized("Mirror Copilot for Android 无法运行")
        alert.informativeText = message
        alert.runModal()
        #endif
        NSApp.terminate(nil)
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, message.name == "environment",
              message.frameInfo.securityOrigin.host == "127.0.0.1",
              message.frameInfo.securityOrigin.port == origin?.port else { return }
        guard let source = message.webView else { return }
        if message.body as? String == "voice" { voice.start(source); return }
        if message.body as? String == "cancel-voice" { voice.cancel(source); return }
        if let setting = (message.body as? [String:Bool])?["comfort"] {
            UserDefaults.standard.set(setting,forKey:"copilot.comfort")
            source.pageZoom = setting ? 1.08 : 1
            return
        }
        if let code = (message.body as? [String:String])?["language"],
           ["system","en","zh-CN","ja","ko","de","fr","es"].contains(code) {
            displayLanguage = resolveLanguage(code)
            setupMenus()
            for target in [window!] + Array(extra.keys) {
                guard let view = target.contentView as? WKWebView, view !== source else { continue }
                view.callAsyncJavaScript("interfaceLanguage.apply(code)", arguments:["code":code],
                                         in:nil,in:.page,completionHandler:nil)
            }
            return
        }
        if let title = (message.body as? [String:String])?["device"] {
            source.window?.title = title.isEmpty ? "Mirror Copilot for Android" : "Mirror Copilot for Android · " + String(title.prefix(56))
            return
        }
        switch message.body as? String {
        case "new-window": newDevice()
        case "show": editEnvironment()
        case "install-cli": installCLI(source)
        case "microphone", "speech":
            let key = message.body as? String == "speech" ? "Privacy_SpeechRecognition" : "Privacy_Microphone"
            if let url = URL(string:"x-apple.systempreferences:com.apple.preference.security?" + key) { NSWorkspace.shared.open(url) }
        default: break
        }
    }

    @objc private func editEnvironment() {
        guard !stopping, !editing else { return }
        editing = true
        defer { editing = false }
        if EnvironmentEditor().present() { restartBridge() }
    }

    private var editing = false
    private var firstLaunch = true
    private func restartBridge() {
        for child in Array(extra.keys) { child.close() }
        let previous = bridge
        previous.terminationHandler = nil
        if previous.isRunning {
            previous.terminate()
            previous.waitUntilExit()
        }
        origin = nil
        startBridge()
    }

    private func startBridge() {
        do {
            bridge = try MirrorEnvironment().process(check: false)
        } catch {
            if EnvironmentEditor().present(reason: error.localizedDescription) { startBridge() }
            else { NSApp.terminate(nil) }
            return
        }
        let bridge = self.bridge
        if firstLaunch, CommandLine.arguments.count == 3, CommandLine.arguments[1] == "--connect" {
            bridge.arguments = (bridge.arguments ?? []) + ["--serial", CommandLine.arguments[2], "--autostart"]
        }
        firstLaunch = false
        #if SMOKE
        bridge.environment = ProcessInfo.processInfo.environment.merging(["ANDROID_MIRROR_SMOKE": "1"]) { _, new in new }
        #endif
        var environment = bridge.environment ?? ProcessInfo.processInfo.environment
        environment["MIRROR_SYSTEM_LANGUAGE"] = systemLanguage
        bridge.environment = environment
        let pipe = Pipe()
        bridge.standardOutput = pipe
        bridge.terminationHandler = { [weak self] bridge in
            DispatchQueue.main.async {
                guard let self, self.bridge === bridge, !self.stopping else { return }
                self.fail(localized("本地服务已停止，请检查 Python 3 和 Android SDK。"))
            }
        }
        do { try bridge.run() } catch { return fail(error.localizedDescription) }
        DispatchQueue.global().async {
            let line = String(decoding: pipe.fileHandleForReading.availableData, as: UTF8.self)
                .trimmingCharacters(in: .whitespacesAndNewlines)
            DispatchQueue.main.async {
                guard !self.stopping, self.bridge === bridge else { return }
                guard line.hasPrefix("MIRROR_URL=http://127.0.0.1:"),
                      let url = URL(string: String(line.dropFirst("MIRROR_URL=".count))) else {
                    return self.fail(localized("本地服务启动失败，请检查 Python 3 和应用资源。"))
                }
                self.origin = url
                self.web.load(URLRequest(url: url))
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 15) {
            if self.bridge === bridge && self.origin == nil { self.fail(localized("本地投屏服务启动超时。")) }
        }
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if action.shouldPerformDownload && ["blob","data"].contains(url.scheme) {
            return decisionHandler(.download)
        }
        let local = url.scheme == "http" && url.host == "127.0.0.1" && url.port == origin?.port
        decisionHandler(local || url.absoluteString == "about:blank" ? .allow : .cancel)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedFilename
        panel.beginSheetModal(for: window) { result in
            completionHandler(result == .OK ? panel.url : nil)
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if UserDefaults.standard.bool(forKey:"copilot.comfort") {
            webView.pageZoom = 1.08
            webView.evaluateJavaScript("document.body.classList.add('comfort');document.getElementById('comfort').checked=true")
        }
        guard webView === web else {
            #if SMOKE
            if let child = webView.window, let id = extra[child] {
                webView.callAsyncJavaScript("await window.diagnostics.ready; return (await api('/diagnostics')).window_id===id && !session",
                                            arguments:["id":id], in:nil, in:.page) { result in
                    print("Secondary window isolated", result, "group", child.tabbedWindows?.count ?? 0)
                }
            }
            #endif
            return
        }
        window.title = "Mirror Copilot for Android"
        if showLinks && !needsGuide {
            showLinks = false
            web.evaluateJavaScript("if(document.getElementById('deep-links').hidden)document.getElementById('toggle-links').click()")
        }
        if showEnvironment && !needsGuide {
            showEnvironment = false
            DispatchQueue.main.async { self.editEnvironment() }
        } else if needsGuide {
            showEnvironment = false
            web.evaluateJavaScript("window.setupUI.open('connect')") { _,error in
                if error == nil {
                    UserDefaults.standard.set(true,forKey:"copilot.onboarded")
                    self.needsGuide = false
                }
            }
        }
        #if SMOKE
        if CommandLine.arguments.contains("--windows") { newDevice() }
        runChecks(webView)
        #endif
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if webView === web { fail(error.localizedDescription) } else { webView.window?.close() }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        stopping = true
        guard bridge.isRunning else { return .terminateNow }
        bridge.terminationHandler = nil
        bridge.terminate()
        DispatchQueue.global().async {
            self.bridge.waitUntilExit()
            DispatchQueue.main.async { sender.reply(toApplicationShouldTerminate: true) }
        }
        return .terminateLater
    }
}

let app = NSApplication.shared
let delegate = MirrorApp()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
