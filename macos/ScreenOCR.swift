import WebKit
import Vision

// Run one local request at a time, independent of the WebKit worker's CPU budget.
final class ScreenOCR: NSObject, WKScriptMessageHandlerWithReply {
    private let queue = DispatchQueue(label: "MirrorCopilot.ScreenOCR", qos: .userInitiated)
    private var current: VNRecognizeTextRequest?

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        let origin = message.frameInfo.securityOrigin
        guard message.frameInfo.isMainFrame, origin.host == "127.0.0.1",
              message.webView?.url?.port == origin.port, let body = message.body as? String else {
            replyHandler(nil, "无效的识别请求")
            return
        }
        if body == "cancel" {
            current?.cancel()
            replyHandler(true, nil)
            return
        }
        guard body.utf8.count < 12_000_000 else {
            replyHandler(nil, "画面过大")
            return
        }
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["zh-Hans", "en-US"]
        request.usesLanguageCorrection = false
        current = request
        queue.async {
            do {
                guard let data = Data(base64Encoded: body) else { throw CocoaError(.fileReadCorruptFile) }
                try VNImageRequestHandler(data: data).perform([request])
                let lines: [[String: Any]] = (request.results ?? []).compactMap { observation in
                    guard let best = observation.topCandidates(1).first else { return nil }
                    let r = observation.boundingBox
                    return ["text": best.string, "score": Double(best.confidence),
                            "rect": [r.minX, 1-r.maxY, r.width, r.height]]
                }
                DispatchQueue.main.async {
                    if self.current === request { self.current = nil }
                    replyHandler(lines, nil)
                }
            } catch {
                DispatchQueue.main.async {
                    if self.current === request { self.current = nil }
                    replyHandler(nil, error.localizedDescription)
                }
            }
        }
    }
}
