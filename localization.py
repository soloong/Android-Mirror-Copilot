"""Shared display preference, independent of the temporary HTTP port."""
import json
import os
from pathlib import Path
import tempfile

LANGUAGES = ('en','zh-CN','ja','ko','de','fr','es')
PREFERENCE = Path.home()/'.android-web-mirror'/'language'
CATALOG = Path(__file__).resolve().parent/'web'/'messages.json'


def language():
    try:
        value = PREFERENCE.read_text(encoding='utf-8').strip()
        if value in LANGUAGES:
            return value
    except (OSError, UnicodeError):
        pass
    return 'en'


def save(value):
    if value not in LANGUAGES:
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
    strings = json.loads(CATALOG.read_text(encoding='utf-8')).get(language(),{})
    def translate(text):
        key = text.strip()
        return text.replace(key, strings[key], 1) if key in strings else text
    return translate
