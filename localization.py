"""Shared display preference, independent of the temporary HTTP port."""
import json
import os
import locale
import sys
from pathlib import Path
import tempfile

LANGUAGES = ('en','zh-CN','ja','ko','de','fr','es')
PREFERENCE = Path.home()/'.android-web-mirror'/'language'
CATALOG = Path(__file__).resolve().parent/'web'/'messages.json'


def match_language(tag):
    primary = tag.lower().replace('_','-').split('.')[0].split('-')[0]
    if primary == 'zh':
        return 'zh-CN'
    return primary if primary in LANGUAGES else 'en'


def system_language():
    if sys.platform == 'darwin':
        # Finder launches may have no LANG. Native WebKit and Swift use the same preference.
        tag = os.getenv('MIRROR_SYSTEM_LANGUAGE')
        if not tag:
            import subprocess
            try:
                raw = subprocess.check_output(['/usr/bin/defaults','read','-g','AppleLanguages'],
                                              timeout=2,stderr=subprocess.DEVNULL,text=True)
                tag = raw.strip(' ()\n').split(',')[0].strip(' "\n')
            except (OSError,subprocess.SubprocessError):
                tag = None
        if tag:
            return match_language(tag)
    elif sys.platform == 'win32':
        import ctypes
        tag = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        if tag:
            return match_language(tag)
    tag = next((os.environ[k] for k in ('LC_ALL','LC_MESSAGES','LANGUAGE','LANG') if os.getenv(k)), 'en')
    return match_language(tag.split(':')[0])


def language():
    try:
        value = PREFERENCE.read_text(encoding='utf-8').strip()
        if value in LANGUAGES:
            return value
    except (OSError, UnicodeError):
        pass
    return 'system'


def save(value):
    if value != 'system' and value not in LANGUAGES:
        raise ValueError('Unsupported language')
    PREFERENCE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=PREFERENCE.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(value.encode('ascii'))
            f.close()
            os.replace(tmp,PREFERENCE)
        finally:
            tmp.unlink(missing_ok=True)


def translator():
    code = language()
    strings = json.loads(CATALOG.read_text(encoding='utf-8')).get(system_language() if code=='system' else code,{})
    def translate(text):
        key = text.strip()
        return text.replace(key, strings[key], 1) if key in strings else text
    return translate
