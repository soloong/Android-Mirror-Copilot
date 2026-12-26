# Mirror Copilot for Android

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **Deutsch** · [Français](README.fr.md) · [Español](README.es.md)

Spiegle Android-Smartphones, Tablets und Fernseher auf dem Computer. Lies Texte lokal aus, prüfe den Fokus und teste die aktuelle Anzeige. Die App funktioniert ohne KI-Konto. CLI und MCP nutzen dieselbe Sitzung.

## Downloads · [v2.5.0](https://github.com/soloong/Android-Mirror-Copilot/releases/tag/v2.5.0)

| Paket | Start |
| --- | --- |
| [macOS 14.5+ · Apple Silicon / Intel · DMG](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-macOS-universal.dmg) | In den Ordner Programme kopieren |
| [Windows x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-windows-x64.zip) | `Start.cmd` |
| [Linux x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-linux-x64.zip) | `sh Start.sh` |
| [Universelles ZIP · Python 3.9+](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-portable.zip) | `Start.cmd` / `Start.command` / `sh Start.sh` |

[SHA-256](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SHA256SUMS-2.5.0.txt) · [SBOM](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SBOM-2.5.0.cdx.json)

Der macOS-Build ist ad hoc signiert und nicht von Apple notarisiert. Die Versionen für Windows und Linux sind experimentell. Entpacke ZIP-Dateien vollständig. Das universelle Paket benötigt Python ab 3.9. Die portablen Versionen verwenden Chrome oder Edge mit H.264-WebCodecs.

## Schnellstart

1. Installiere die Android SDK Platform-Tools. ADB wird in einem vorhandenen SDK automatisch gesucht. Die plattformspezifischen Pakete enthalten Python und den scrcpy-Server.
2. Aktiviere USB-Debugging, verbinde das Gerät und prüfe den Fingerabdruck des Computers vor der Freigabe.
3. Wähle ein Gerät und klicke auf **Spiegelung starten**. Mit **Text erkennen** liest du Text aus. Unter **Visuelle Prüfungen** erstellst du Tests.

Wähle die Sprache in der Symbolleiste oder bei der Einrichtung. Englisch ist voreingestellt. Deine Auswahl wird gespeichert. OCR-Modell und Sprachbefehle sind für Chinesisch ausgelegt.

## Zugriff und Datenschutz

**Nur ansehen** blockiert neue Eingaben. Aktiviere **Automatischer Test** nur für vertrauenswürdige Clients. Aufnahme, ADB Shell und das vorab ausgewählte lokale Python-Skript brauchen jeweils eine eigene Freigabe für maximal 15 Minuten. Prüfe Bildschirmfotos und Ausgaben vor dem Teilen.

## Aus dem Quellcode starten

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

Der erste Befehl lädt die OCR-Dateien und prüft sie. Der folgende Befehl listet die Fenster auf. `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.
