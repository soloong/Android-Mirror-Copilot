#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p dist
app="${BUILD_OUTPUT_DIR:-dist}/Mirror Copilot for Android.app"
flags=(-O)
if [[ "${1:-}" == --smoke ]]; then
    app="dist/MirrorCheck.app"
    flags=(-Onone -DSMOKE)
fi
tmp=$(mktemp -d "$PWD/dist/build.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
bundle="$tmp/Mirror Copilot for Android.app"
resources="$bundle/Contents/Resources"
root="$resources/Mirror"
mkdir -p "$bundle/Contents/MacOS" "$root/ocr-lab" "$tmp/Mirror.iconset"
cp localization.py device_lease.py access_policy.py tool_catalog.py link_import.py THIRD_PARTY.md LICENSE android-copilot packets.py vision.py frame_bus.py lan.py agent_access.py AGENT-GUIDE.md parallel.py copilot_mcp.py recording.py ocr_mcp.py server.py diagnostics.py regression.py case_lab.py run_extras.py speed_proxy.py comparison.py runtime_profile.py runtime_metrics.py profile_report.py mcp_stdio.py mirror_mcp.py test_sequence.py "$root/"
clang -O3 -Wall -Werror -dynamiclib -install_name @rpath/packet.dylib -arch arm64 -arch x86_64 -mmacosx-version-min=14.5 native/packet.c -o "$root/packet.dylib"
otool -D "$root/packet.dylib" | grep -Fxq '@rpath/packet.dylib'
codesign --force --sign - "$root/packet.dylib"
cp macos/cli.command "$root/"
python3 -B portable/resources.py "$root"
python3 -B portable/sbom.py portable > "$root/SBOM.cdx.json"
cp macos/Info.plist "$bundle/Contents/"
if [[ "${1:-}" == --smoke ]]; then
    plutil -replace CFBundleIdentifier -string org.mirrorcopilot.check "$bundle/Contents/Info.plist"
fi
cp macos/Mirror.icns "$resources/"
minimum=$(plutil -extract LSMinimumSystemVersion raw macos/Info.plist)
swiftc -target "$(uname -m)-apple-macosx$minimum" -module-cache-path "$PWD/dist/modules" "${flags[@]}" macos/main.swift macos/Voice.swift macos/ScreenOCR.swift macos/Environment.swift macos/Smoke.swift -o "$bundle/Contents/MacOS/MirrorCopilot"
codesign --force --sign - "$bundle"
codesign --verify --strict "$bundle"
if [[ -e "$app" ]]; then mv "$app" "$tmp/previous.app"; fi
mv "$bundle" "$app"
echo "$app"
