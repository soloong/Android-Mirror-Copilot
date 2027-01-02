#!/usr/bin/env bash
# Build only. The temporary key belongs to this demo and is never distributed.
set -euo pipefail
cd "$(dirname "$0")"
sdk=${ANDROID_HOME:?Set ANDROID_HOME to your Android SDK}
export PATH="$sdk/build-tools/${BUILD_TOOLS:-35.0.0}:$PATH"
jar="$sdk/platforms/android-31/android.jar"
out=$(mktemp -d "${TMPDIR:-/tmp}/mirror-lab.XXXXXX")
cp AndroidManifest.xml Demo.java "$out/"
cd "$out"
if [[ ${1:-fixed} == before ]]; then
    sed 's/passed = !passed;/passed = "Ready".contentEquals(status.getText());/' Demo.java > old.java
    mv old.java Demo.java
    sed 's/package="io.github.soloong.mirrorstory"/package="io.github.soloong.mirrorstory.before"/;s/android:name=".Demo"/android:name="io.github.soloong.mirrorstory.Demo"/' AndroidManifest.xml > old.xml
    mv old.xml AndroidManifest.xml
elif [[ ${1:-fixed} != fixed ]]; then
    echo 'Use before or fixed' >&2
    exit 2
fi
javac -source 8 -target 8 -cp "$jar" -d . Demo.java
d8 --lib "$jar" --min-api 26 --output . io/github/soloong/mirrorstory/Demo*.class
aapt package -f -M AndroidManifest.xml -I "$jar" -F base.apk
aapt add base.apk classes.dex
zipalign -f 4 base.apk aligned.apk
if [ ! -f demo.jks ]; then keytool -genkeypair -alias demo -keystore demo.jks -storepass android -keypass android -keyalg RSA -dname CN=Demo -validity 7; fi
apksigner sign --ks demo.jks --ks-pass pass:android --out demo.apk aligned.apk
echo "Built $out/demo.apk"
