# Mirror Copilot for Android

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **한국어** · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md)

컴퓨터에서 Android 휴대전화, 태블릿, TV 화면을 미러링하고 로컬 문자 인식, 포커스 확인 및 시각적 테스트를 실행할 수 있습니다. AI 계정 없이도 사용할 수 있으며 CLI와 MCP가 같은 세션을 공유합니다.

## 다운로드 · [v2.5.0](https://github.com/soloong/Android-Mirror-Copilot/releases/tag/v2.5.0)

| 패키지 | 실행 방법 |
| --- | --- |
| [macOS 14.5+ · Apple Silicon / Intel · DMG](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-macOS-universal.dmg) | 응용 프로그램 폴더로 복사 |
| [Windows x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-windows-x64.zip) | `Start.cmd` |
| [Linux x64 · ZIP](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-linux-x64.zip) | `sh Start.sh` |
| [범용 ZIP · Python 3.9+](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/Mirror-Copilot-for-Android-2.5.0-portable.zip) | `Start.cmd` / `Start.command` / `sh Start.sh` |

[SHA-256](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SHA256SUMS-2.5.0.txt) · [SBOM](https://github.com/soloong/Android-Mirror-Copilot/releases/download/v2.5.0/SBOM-2.5.0.cdx.json)

macOS 빌드는 임시 서명을 사용하며 Apple 공증을 받지 않았습니다. Windows 및 Linux 버전은 시험용입니다. ZIP 파일의 압축을 모두 푸세요. 범용 버전에는 Python 3.9 이상이 필요합니다. 휴대용 버전은 H.264 WebCodecs를 지원하는 Chrome 또는 Edge를 사용합니다.

## 빠른 시작

1. Android SDK Platform-Tools를 설치하세요. 기존 SDK에서 ADB를 자동으로 찾을 수 있습니다. 운영 체제별 패키지에는 Python과 scrcpy 서버가 포함되어 있습니다.
2. 기기에서 USB 디버깅을 켜고 컴퓨터에 연결하세요. 컴퓨터 지문을 확인한 후 연결을 허용하세요.
3. 기기를 선택하고 **미러링 시작**을 누르세요. **텍스트 인식**으로 화면을 읽거나 **시각적 검증**으로 테스트를 만드세요.

도구 모음이나 초기 설정 화면에서 언어를 선택하세요. 기본 언어는 영어이며 선택한 언어가 저장됩니다. 내장 OCR과 음성 명령은 중국어용입니다.

## 권한 및 개인정보

**보기 전용**에서는 새 입력이 차단됩니다. 신뢰하는 클라이언트에만 **자동 테스트**를 허용하세요. 녹화, ADB Shell, 지정한 로컬 Python 스크립트는 각각 최대 15분간 별도 승인이 필요합니다. 공유 전에 화면과 도구 출력을 확인하세요.

## 소스에서 실행

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

첫 번째 명령은 OCR 파일을 다운로드하고 검증합니다. 창 목록을 확인하려면 다음 명령을 사용하세요. `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.
