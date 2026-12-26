import Speech
import AVFoundation
import WebKit

// One explicit, offline utterance. Never send recognized text as an action.
final class Voice {
    private weak var view: WKWebView?
    private var generation = UUID()
    private var engine: AVAudioEngine?
    private var task: SFSpeechRecognitionTask?
    private let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "zh-CN"))
    private var partial = ""

    func cancel(_ source: WKWebView) {
        if view === source { finish("", localized("已取消")) }
    }

    private func finish(_ text: String, _ error: String) {
        generation = UUID()
        engine?.stop()
        engine?.inputNode.removeTap(onBus: 0)
        engine = nil
        task?.cancel()
        task = nil
        partial = ""
        view?.callAsyncJavaScript("window.studio.transcript(text,error)",
            arguments: ["text": text, "error": error], in: nil, in: .page, completionHandler: nil)
        view = nil
    }

    func start(_ source: WKWebView) {
        finish("", localized("已取消"))
        view = source
        guard let recognizer, recognizer.supportsOnDeviceRecognition, recognizer.isAvailable else {
            finish("", localized("本机普通话离线识别不可用，可在输入框使用系统听写"))
            return
        }
        let id = generation
        AVCaptureDevice.requestAccess(for: .audio) { allowed in
            DispatchQueue.main.async {
                guard id == self.generation else { return }
                guard allowed else { self.finish("", localized("未允许麦克风访问")); return }
                SFSpeechRecognizer.requestAuthorization { status in
                    DispatchQueue.main.async {
                        guard id == self.generation else { return }
                        guard status == .authorized, source.window?.isKeyWindow == true else {
                            self.finish("", localized("请检查语音权限，并保持窗口在前台"))
                            return
                        }
                        self.listen(recognizer, id)
                    }
                }
            }
        }
    }

    private func listen(_ recognizer: SFSpeechRecognizer, _ id: UUID) {
        let audio = AVAudioEngine()
        let input = audio.inputNode
        let format = input.outputFormat(forBus: 0)
        guard format.channelCount > 0, format.sampleRate > 0 else {
            finish("", localized("未检测到麦克风"))
            return
        }
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = true
        input.installTap(onBus: 0, bufferSize: 1024, format: format) { data, _ in request.append(data) }
        engine = audio
        do { try audio.start() } catch { finish("", error.localizedDescription); return }
        task = recognizer.recognitionTask(with: request) { result, error in
            DispatchQueue.main.async {
                guard self.generation == id else { return }
                if let result { self.partial = result.bestTranscription.formattedString }
                if result?.isFinal == true { self.finish(self.partial, "") }
                else if let error { self.finish("", error.localizedDescription) }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now()+10) {
            if self.generation == id { self.finish(self.partial, self.partial.isEmpty ? localized("没有识别到指令") : "") }
        }
    }
}
