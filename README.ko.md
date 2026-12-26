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

처음에는 시스템 언어를 사용하며 지원하지 않는 언어는 영어로 표시됩니다. 도구 모음 또는 초기 설정 화면에서 언어를 바꾸고 ‘시스템 설정’으로 되돌릴 수 있습니다. 내장 OCR과 음성 명령은 중국어용입니다.

## 화면 미리보기

### 실시간 미러링 및 진단

![실시간 미러링 및 진단](docs/previews/mirror.webp)

### 시각적 검증 편집기

![시각적 검증 편집기](docs/previews/assertions.webp)

### OCR 영역 및 신뢰도

![OCR 영역 및 신뢰도](docs/previews/ocr.webp)

## 권한 및 개인정보

**보기 전용**에서는 새 입력이 차단됩니다. 신뢰하는 클라이언트에만 **자동 테스트**를 허용하세요. 녹화, ADB Shell, 지정한 로컬 Python 스크립트는 각각 최대 15분간 별도 승인이 필요합니다. 공유 전에 화면과 도구 출력을 확인하세요.

## 기기 연결

USB 연결 시 기기 잠금을 해제하고 데이터 케이블을 연결하세요. unauthorized가 표시되면 기기에서 컴퓨터 지문을 확인하고 디버깅을 허용하세요. 아래 명령으로 ADB 버전과 연결 상태를 확인합니다.

```sh
adb version
adb devices -l
```

무선 디버깅은 먼저 페어링하세요. 기기 찾기는 ADB mDNS, 최근 주소, 로컬 이웃 캐시를 사용합니다. 목록에 보여도 ADB가 켜져 있다고 보장할 수 없습니다. 포트를 비우면 5555를 사용하며 기기에서 다른 포트를 안내하면 직접 입력하세요.

```sh
adb mdns services
```

다른 기기는 새 창에서 선택합니다. 최대 4개 탭의 조작 모드, 프레임 대기열, 녹화 상태는 서로 독립적입니다. 같은 기기를 다른 창에서 쓰려면 기존 창에서 먼저 해제하세요. macOS에서는 ⌘T로 새 창을 열고 ⌘1로 돌아갑니다.

## 텍스트 인식과 일시적 메뉴

텍스트 인식은 미러링을 멈추지 않고 스냅샷을 분석합니다. 한 줄을 드래그하고 결과에 마우스를 올려 위치를 확인하세요. JSON에는 텍스트, 신뢰도 및 원본 픽셀 좌표가 포함됩니다. 낮은 점수나 빈 화면만으로 항목이 없다고 판단하지 마세요.

```sh
android-copilot ocr
android-copilot find "设置"
android-copilot wait-text "保存成功"
```

사라지는 메뉴는 자동 테스트에서 mirror_press_and_read로 확인합니다. 메뉴 키를 한 번만 누르고 새 프레임에서 최대 2초간 텍스트를 찾습니다. 기기에 맞게 문구를 수정하세요. 시간 초과 시 키를 다시 보내지 않습니다.

```json
{"key":82,"text":"播放","settle_ms":150,"timeout_ms":2000}
```

## 재사용 가능한 시각적 테스트

편집기에서 화면을 갱신하고 영역을 드래그해 OCR 범위를 제한하거나 클릭해 색을 고릅니다. 테두리 색만으로 포커스를 판단하지 말고 리소스 ID 조건을 추가하세요. OCR과 픽셀은 같은 프레임에서 확인하며 UI 트리는 별도로 수집합니다.

아래 내용을 case.json으로 저장하고 텍스트와 리소스 ID를 실제 값으로 바꿉니다. 세 조건을 모두 만족해야 통과합니다. 하나만 맞아도 되면 any를 사용하고 조건을 반전하려면 absent를 사용합니다.

```json
{
  "title": "Playback",
  "stop_on_failure": true,
  "steps": [
    {
      "label": "Player",
      "mode": "all",
      "timeout_ms": 5000,
      "conditions": [
        {"ocr":"暂停","min_score":0.6,"exact":false},
        {"ui":"id/play","field":"resource-id","source":"activity_views","focused":true},
        {"color":"ffffff","tolerance":16,"min_pixels":20}
      ]
    }
  ]
}
```

```sh
android-copilot run-case case.json -o report.json
```

테스트당 1~10단계, 단계당 1~8개 조건을 지원합니다. 제한 시간은 단계별 100~15,000ms, 전체 30초입니다. 재실행하려면 테스트를 저장하고 측정 결과는 보고서로 내보내세요. 종료 코드는 성공 0, 조건 불일치 2, 실행 오류 1입니다.

## CLI 및 이미지 비교

데스크톱 앱을 실행한 상태에서 설치된 android-copilot 또는 소스 폴더의 ./android-copilot을 사용하세요. 명령 앞에 --window로 탭을 선택하세요. 기본값은 main입니다. 출력 파일 이름은 매번 새로 지정합니다.

```sh
android-copilot windows
android-copilot --device DEVICE_SERIAL inspect --json
android-copilot --window main screenshot -o pad.png
android-copilot find-color 32DB79 --tolerance 8
android-copilot visual-focus ffffff --tolerance 16
android-copilot compare -o baseline.png
```

compare가 반환한 frame_id를 FRAME_ID로 설정합니다. 원본 픽셀 좌표는 x, y, 너비, 높이 순서입니다. RGB 허용 오차는 채널당 0~255입니다. 저장한 최근 프레임 4개는 해상도 변경 또는 연결 종료 시 사라집니다. 재사용할 때는 PNG를 쓰세요.

```sh
android-copilot compare --reference-id "$FRAME_ID" --box 0 0 400 240
android-copilot find-image --template-id "$FRAME_ID" --template-box 12 18 32 32 --tolerance 8
android-copilot find-image --template icon.png --limit 3
```

## MCP 클라이언트 연결

진단의 MCP 패널에서 클라이언트를 선택하고 제한된 읽기 권한으로 연결을 테스트하세요. 생성된 stdio 항목을 기존 설정에 병합하고 클라이언트를 다시 로드하세요. 전체 권한에서는 mirror_capabilities를 먼저 호출하고 current.mode와 current.grants를 확인하세요.

[AGENT-GUIDE.md](AGENT-GUIDE.md) · [MCP-AUDIT.md](MCP-AUDIT.md)

| CLI | MCP |
| --- | --- |
| `windows` | `mirror_windows` |
| `inspect` | `mirror_inspect` |
| `ocr` / `find` | `mirror_ocr` / `mirror_find_text` |
| `screenshot` | `mirror_screenshot` |
| `wait-visual` / `run-case` | `mirror_wait_visual` / `mirror_run_case` |
| `call mirror_ui_state` | `mirror_ui_state` |
| `call mirror_operation_history` | `mirror_operation_history` |

### `mirror_sequence` · Automation

```json
{
  "steps": [
    {"key":20},
    {"key":23,"condition":"text","text":"设置"}
  ]
}
```

## 딥 링크와 테스트 데이터

사용자 지정 URI나 HTTPS 링크를 붙여넣거나 CSV, TSV, XLSX, JSON, TXT, Markdown을 가져오세요. 행별 오류와 대상 패키지를 확인합니다. 가져오기만으로 전송되지 않습니다. 예시를 실제 앱에 맞게 수정하고 탭을 닫기 전에 내보내세요.

```json
{
  "cases": [
    {
      "title": "Product",
      "uri": "demo://detail?id=123",
      "package": "com.example.app",
      "expected": "商品详情",
      "steps": [{"conditions":[{"ocr":"商品详情"}]}]
    }
  ]
}
```

## 녹화, 보조 화면 및 시간 측정

모드 선택 후 녹화를 허용하세요. 기존 H.264 스트림의 다음 키프레임부터 녹화하고 중지하면 무음 MP4가 저장됩니다. 변경 기록은 최근 축소판 24개까지 보관합니다. 매우 짧은 팝업은 놓칠 수 있습니다.

```sh
android-copilot record status
```

화면 목록에서 논리 display_id를 확인합니다. 보조 화면을 캡처해도 입력 대상은 바뀌지 않습니다. secondary_minus_main_ms가 양수이면 보조 화면이 늦게 수신된 것입니다. 프레임 나이를 확인하세요. 기기 캡처 및 인코딩 시간은 제외됩니다.

```sh
android-copilot call mirror_display_screenshot
android-copilot sync-displays 2
```

## 문제 해결

빈 화면이면 첫 프레임 및 최근 수신·표시 시간을 확인하세요. 정지 화면은 새 프레임이 없을 수 있습니다. OCR이 실패하면 범위를 좁히거나 UI 트리를 확인하세요. 제어 거부 시 창, 모드, 남은 권한을 확인하세요. 시간 초과만으로 입력을 반복하지 마세요.

```sh
android-copilot diagnose
android-copilot call mirror_stream_health
android-copilot call mirror_operation_history
```

## 소스에서 실행

```sh
python3 ocr-lab/prepare.py
python3 -B desktop.py --desktop-ocr
```

첫 번째 명령은 OCR 파일을 다운로드하고 검증합니다. 창 목록을 확인하려면 다음 명령을 사용하세요. `./android-copilot windows`

[安装与升级 / Install](INSTALL.md) · [中文使用手册](GUIDE.zh-CN.md) · [MCP](AGENT-GUIDE.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Privacy](PRIVACY.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY.md)

Android is a trademark of Google LLC. This independent project is not affiliated with Google or Microsoft.
