# Mirror Copilot for Android

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · **Français** · [Español](README.es.md)

Affichez l’écran de votre téléphone, tablette ou téléviseur Android sur votre ordinateur. Lisez le texte localement, vérifiez le focus et testez l’affichage en direct. Aucun compte IA n’est requis. La CLI et MCP peuvent partager la même session.

## Téléchargements · [v2.5.0](https://github.com/soloong/Android-Mirror-Copilot/releases/tag/v2.5.0)

| Paquet | Lancement |
| --- | --- |
| [macOS 14.5+ · Apple Silicon / Intel · DMG](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-macOS-universal.dmg) | Copier dans Applications |
| [Windows x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-windows-x64.zip) | `Start.cmd` |
| [Linux x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-linux-x64.zip) | `sh Start.sh` |
| [ZIP universel · Python 3.9+](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-portable.zip) | `Start.cmd` / `Start.command` / `sh Start.sh` |

[SHA-256](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SHA256SUMS-2.5.0.txt) · [SBOM](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SBOM-2.5.0.cdx.json)

La version macOS possède une signature ad hoc, sans notarisation Apple. Les versions Windows et Linux sont expérimentales. Décompressez entièrement le ZIP. Le paquet universel nécessite Python 3.9 ou plus. Les versions portables utilisent Chrome ou Edge avec WebCodecs H.264.

## Démarrage rapide

1. Installez les Android SDK Platform-Tools. L’application recherche ADB dans le SDK existant. Les paquets propres à chaque système incluent Python et le serveur scrcpy.
2. Activez le débogage USB et connectez votre appareil. Vérifiez l’empreinte de l’ordinateur avant d’autoriser la connexion.
3. Choisissez un appareil, puis **Démarrer la recopie**. Utilisez **Lire le texte** pour la reconnaissance ou **Vérifications visuelles** pour créer un test.

Choisissez la langue dans la barre d’outils ou le guide de configuration. La langue par défaut est l’anglais. Votre choix est enregistré. Le modèle OCR intégré et les commandes vocales sont conçus pour le chinois.

## Accès et confidentialité

**Lecture seule** bloque les nouvelles commandes. Réservez le mode **Test automatique** aux clients de confiance. L’enregistrement, ADB Shell et le script Python local présélectionné exigent chacun une autorisation de 15 minutes maximum. Vérifiez les captures et résultats avant de les partager.

## Exécution depuis les sources

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

La première commande télécharge et vérifie les fichiers OCR. Pour afficher les fenêtres, exécutez `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.
