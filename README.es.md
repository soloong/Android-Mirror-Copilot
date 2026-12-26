# Mirror Copilot for Android

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · **Español**

Duplica la pantalla de un teléfono, una tableta o un televisor Android en tu ordenador. Lee texto localmente, revisa el foco y ejecuta pruebas visuales en directo. No necesitas una cuenta de IA. La CLI y MCP pueden compartir la misma sesión.

## Descargas · [v2.5.0](https://github.com/soloong/Android-Mirror-Copilot/releases/tag/v2.5.0)

| Paquete | Inicio |
| --- | --- |
| [macOS 14.5+ · Apple Silicon / Intel · DMG](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-macOS-universal.dmg) | Copiar en Aplicaciones |
| [Windows x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-windows-x64.zip) | `Start.cmd` |
| [Linux x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-linux-x64.zip) | `sh Start.sh` |
| [ZIP universal · Python 3.9+](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-portable.zip) | `Start.cmd` / `Start.command` / `sh Start.sh` |

[SHA-256](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SHA256SUMS-2.5.0.txt) · [SBOM](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SBOM-2.5.0.cdx.json)

La versión de macOS tiene firma ad hoc y no está notarizada por Apple. Las versiones para Windows y Linux son experimentales. Descomprime el ZIP completo. El paquete universal requiere Python 3.9 o posterior. Las versiones portátiles usan Chrome o Edge con WebCodecs H.264.

## Inicio rápido

1. Instala Android SDK Platform-Tools. La aplicación busca ADB en el SDK existente. Los paquetes por plataforma incluyen Python y el servidor de scrcpy.
2. Activa la depuración USB y conecta tu dispositivo. Verifica la huella digital del ordenador antes de autorizarlo.
3. Elige un dispositivo y pulsa **Duplicar pantalla**. Usa **Leer texto** para reconocer texto o **Verificaciones visuales** para crear una prueba.

Elige un idioma en la barra de herramientas o en la guía de configuración. El inglés es el idioma predeterminado. Tu elección se guarda. El OCR integrado y los comandos de voz están diseñados para el chino.

## Acceso y privacidad

**Solo lectura** bloquea las entradas nuevas. Activa **Prueba automática** solo para clientes de confianza. La grabación, ADB Shell y el script local de Python seleccionado requieren permisos independientes de hasta 15 minutos. Revisa las capturas y los resultados antes de compartirlos.

## Ejecución desde el código fuente

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

El primer comando descarga y verifica los archivos OCR. Para mostrar las ventanas, ejecuta `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.
