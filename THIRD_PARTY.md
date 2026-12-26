# Mirror Copilot for Android 2.5 第三方说明

Android is a trademark of Google LLC. 本项目与 Google 和 Microsoft 无隶属关系。

项目根目录 LICENSE 中的 MIT 许可适用于本项目有权授权的原创部分。第三方保留各自版权和许可。以下路径相对于便携包或 Mac 应用 Contents/Resources/Mirror。

| 组件 | 用途及许可 | 来源与随附说明 |
| --- | --- | --- |
| scrcpy-server 3.3.1 | 原版 Android 服务端，Apache-2.0 | [Genymobile](https://github.com/Genymobile/scrcpy/releases/tag/v3.3.1)，见 vendor/scrcpy/NOTICE、LICENSE 和 manifest.json |
| PaddleOCR PP-OCRv4 中文检测、识别模型及字典 | 本机文字识别，Apache-2.0 | [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)，[RapidOCR 1.4.4](https://pypi.org/project/rapidocr-onnxruntime/1.4.4/)，只提取模型文件，许可全文见 vendor/scrcpy/LICENSE |
| ONNX Runtime Web 1.20.1 | WASM 推理，MIT | [Microsoft](https://github.com/microsoft/onnxruntime/tree/v1.20.1)，见 vendor/ONNX-LICENSE.txt |
| CPython 3.12.15 | 专用包内置解释器，PSF License 及附带条款 | [Python](https://docs.python.org/3.12/license.html)，[Astral](https://github.com/astral-sh/python-build-standalone)，来源和校验值见运行时 SOURCE.txt，许可证见 lib/python3.12/LICENSE.txt 或 Windows LICENSE.txt |
| Tcl / Tk | 便携版环境配置界面 | [Tcl/Tk](https://www.tcl-lang.org/)，保留解释器发行包自带说明 |

安装包中的 SBOM.cdx.json 采用 CycloneDX 1.5，列出直接分发的模型、字典、WASM 资源、服务端及构建时使用的解释器归档摘要。解释器内嵌库沿用上游各自的许可，清单未逐一展开其传递依赖。源码仓库不含下载的模型或解释器。

ADB 由使用者通过 Android SDK Platform-Tools 提供。Chrome、Edge、系统 WebKit、系统语音识别和本机视觉服务不随安装包分发。请按供应商条款使用。分发自定义版时需重新检查引入的组件、素材、模型和使用场景。

部分界面译文使用 [Argos Translate](https://github.com/argosopentech/argos-translate) 的离线语言包和 CTranslate2 辅助生成。翻译模型和推理工具不随应用分发。
