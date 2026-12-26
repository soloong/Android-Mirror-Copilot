# Mirror Copilot for Android 中文 OCR 验证页

在本目录执行以下命令。首次准备资源需要网络，后续只需第二条命令。资源约 26 MiB，未纳入 Git。

```sh
python3 prepare.py
python3 -m http.server 8765 --bind 127.0.0.1
```

用 Chrome 打开 [本地验证页](http://127.0.0.1:8765/)，选择截图，点击“识别整屏”。悬停结果可查看对应框和原图坐标。拖框直接识别单行时，请只框一行并留少量边距。页面将位图交给本机 Worker，使用单线程 WASM，不上传图片。Python 仅负责准备资源和提供静态文件。

