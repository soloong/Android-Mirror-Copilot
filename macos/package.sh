#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
minimum=$(plutil -extract LSMinimumSystemVersion raw macos/Info.plist)
version=$(plutil -extract CFBundleShortVersionString raw macos/Info.plist)
out="$PWD/dist/Mirror-Copilot-for-Android-$version-macOS-universal.dmg"
tmp=$(mktemp -d "$PWD/dist/package.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
stage="$tmp/stage"
app="$stage/Mirror Copilot for Android.app"
mkdir -p "$stage"
BUILD_OUTPUT_DIR="$stage" macos/build.sh
bin="$app/Contents/MacOS/MirrorCopilot"
case "$(uname -m)" in
    arm64) other=x86_64 ;;
    x86_64) other=arm64 ;;
    *) exit 1 ;;
esac
swiftc -target "$other-apple-macosx$minimum" -module-cache-path "$PWD/dist/modules" -O macos/{main,Voice,ScreenOCR,Environment,Smoke}.swift -o "$tmp/other"
lipo -create "$bin" "$tmp/other" -output "$tmp/fat"
mv "$tmp/fat" "$bin"
lipo "$bin" -verify_arch arm64 x86_64
for arch in arm64 x86_64; do
    actual=$(otool -arch "$arch" -l "$bin" | awk '$1=="minos"{print $2}')
    echo "$arch minimum macOS $actual"
    test "$actual" = "$minimum"
done
resources="$app/Contents/Resources"
python3 portable/runtime.py arm64 "$resources/python-arm64"
python3 portable/runtime.py apple-darwin "$resources/python-x86_64"
for runtime in "$resources"/python-*; do
    find "$runtime" -type f \( -name '*.so' -o -name '*.dylib' -o -name 'python3.12' \) -exec codesign --force --sign - {} \;
done
"$resources/python-$(uname -m)/bin/python3" -E -s -B -c "import ctypes,ssl,socket,sqlite3"
python3 -B portable/sbom.py macOS > "$resources/Mirror/SBOM.cdx.json"
vendor="$app/Contents/Resources/Mirror/vendor"
mkdir -p "$vendor/ocr"
cp macos/distribution/ONNX-LICENSE.txt "$vendor/ocr/"
cp vendor/scrcpy/LICENSE "$vendor/ocr/Apache-2.0.txt"
cp macos/distribution/安装命令行.command macos/distribution/安装说明.txt "$stage/"
cp THIRD_PARTY.md LICENSE AGENT-GUIDE.md "$stage/"
mkdir -p "$stage/android-copilot/agents"
cp skills/android-copilot/SKILL.md "$stage/android-copilot/"
cp skills/android-copilot/agents/openai.yaml "$stage/android-copilot/agents/"
mkdir -p "$stage/realtime"
cp realtime/{README.md,receiver.py,receiver.html} "$stage/realtime/"
ln -s /Applications "$stage/Applications"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
python3 -B portable/audit.py "$stage"
hdiutil create -volname 'Mirror Copilot for Android' -srcfolder "$stage" -format UDZO -fs HFS+ "$tmp/release.dmg"
hdiutil verify "$tmp/release.dmg"
mv "$tmp/release.dmg" "$out"
shasum -a 256 "$out"
