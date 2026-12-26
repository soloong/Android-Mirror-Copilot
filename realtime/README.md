# 本机 WebRTC 接收端

将 realtime 目录复制到本机。使用 Python 3.9 或更新版本运行，不需要安装 Python 第三方库。保持启动进程和自动打开的浏览器页面运行。推荐使用支持 WebRTC 的 Chrome 或 Edge。

    python3 receiver.py

Windows 也可以用 py -3 替代 python3。在接收页面复制一次性配对码，启动投屏后在「实时视频」中粘贴并点击「开始共享」。接收页面可本机预览无声视频。结束时点击「停止共享」，关闭页面并在终端按 Ctrl+C 退出。默认使用 127.0.0.1:18742 提供本机信令，视频使用 WebRTC 直连，不配置外部 STUN 或 TURN。

如已运行本机兼容 OpenAI Chat Completions 的视觉服务，可改用以下命令，替换模型名和端口。

    python3 receiver.py --model YOUR_MODEL --model-port 1234

最多每秒提交一张 JPEG 到 http://127.0.0.1:1234/v1/chat/completions 。客户端需手动预览并确认建议。请核对模型服务的数据处理方式，只与自己启动的接收端配对，不分享敏感内容。停止共享无法撤回已经发出的请求。
