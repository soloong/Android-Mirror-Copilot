# Mirror Copilot for Android

[English](README.md) · [简体中文](README.zh-CN.md) · **日本語** · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md)

Android スマートフォン、タブレット、テレビの画面をパソコンに表示します。端末上の文字をローカルで読み取り、フォーカスや表示の変化を確認できます。AI アカウントは不要です。CLI と MCP からも同じセッションを利用できます。

## ダウンロード · [v2.5.0](https://github.com/soloong/Android-Mirror-Copilot/releases/tag/v2.5.0)

| パッケージ | 起動方法 |
| --- | --- |
| [macOS 14.5+ · Apple Silicon / Intel · DMG](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-macOS-universal.dmg) | アプリケーションにコピー |
| [Windows x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-windows-x64.zip) | `Start.cmd` |
| [Linux x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-linux-x64.zip) | `sh Start.sh` |
| [汎用 ZIP · Python 3.9+](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-portable.zip) | `Start.cmd` / `Start.command` / `sh Start.sh` |

[SHA-256](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SHA256SUMS-2.5.0.txt) · [SBOM](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SBOM-2.5.0.cdx.json)

macOS 版はアドホック署名済みですが、Apple の公証は受けていません。Windows 版と Linux 版は試験版です。ZIP はすべて展開してください。汎用版には Python 3.9 以上が必要です。ポータブル版では H.264 WebCodecs 対応の Chrome または Edge を使用します。

## クイックスタート

1. Android SDK Platform-Tools をインストールします。既存の SDK から ADB を自動検出できます。各 OS 専用版には Python と scrcpy サーバーが付属します。
2. 端末の USB デバッグを有効にして接続し、パソコンの指紋を確認してから許可します。
3. 端末を選んで「ミラーリング開始」をクリックします。「文字認識」で画面を読み取り、「ビジュアル検証」でテストを作成できます。

ツールバーまたは初期設定画面で言語を選択します。初期値は英語で、選択は保存されます。内蔵 OCR と音声コマンドは中国語向けです。

## 権限とプライバシー

「閲覧のみ」では新たな入力を禁止します。「自動テスト」は信頼できるクライアントにのみ許可してください。録画、ADB Shell、指定したローカル Python スクリプトには、それぞれ最長 15 分間の許可が必要です。共有前に画像や出力を確認してください。

## ソースから実行

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

最初のコマンドで OCR ファイルをダウンロードして検証します。ウインドウ一覧を表示するコマンドは `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.
