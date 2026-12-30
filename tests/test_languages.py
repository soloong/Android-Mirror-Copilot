import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import localization
from portable.docs import DOWNLOAD_VERSION


class Languages(unittest.TestCase):
    def test_preference(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'settings'/'language'
            with patch.object(localization,'PREFERENCE',path):
                self.assertEqual(localization.language(),'system')
                for code in localization.LANGUAGES:
                    localization.save(code)
                    self.assertEqual(localization.language(),code)
                    self.assertEqual(localization.translator()('demo://sample?id=1'),'demo://sample?id=1')
                with self.assertRaises(ValueError):
                    localization.save('../invalid')
                self.assertEqual(localization.language(),'es')
                path.write_bytes(b'\xff')
                self.assertEqual(localization.language(),'system')

                localization.save('ja')
                localization.save('system')
                with patch.object(localization,'system_language',return_value='de'):
                    self.assertEqual(localization.translator()('关闭'),'Schließen')

    def test_system_locales(self):
        for tag,code in [('en-GB','en'),('zh_Hans_CN','zh-CN'),('zh-TW','zh-CN'),('ko_KR.UTF-8','ko'),
                         ('de-AT','de'),('fr-CA','fr'),('es-MX','es'),('ja-JP','ja'),('it-IT','en')]:
            self.assertEqual(localization.match_language(tag),code)

    def test_catalog(self):
        catalog=json.loads(localization.CATALOG.read_text(encoding='utf-8'))
        self.assertEqual(set(catalog),set(localization.LANGUAGES)-{'zh-CN'})
        for labels in catalog.values():
            self.assertEqual(set(labels),set(catalog['en']))
            self.assertTrue(all(isinstance(v,str) and v.strip() for v in labels.values()))
            self.assertNotEqual(labels['开始共享'],labels['停止共享'])
            self.assertNotEqual(labels['观看模式'],labels['自动测试'])
        self.assertEqual(len({labels['启动投屏'] for labels in catalog.values()}),6)

    def test_downloads(self):
        root=localization.CATALOG.parents[1]
        for code in localization.LANGUAGES:
            name='README.md' if code=='en' else 'README.'+code+'.md'
            content=(root/name).read_text(encoding='utf-8')
            first=content.split('\n## ')[1]
            self.assertEqual(len(re.findall(rf'/releases/download/v{re.escape(DOWNLOAD_VERSION)}/[^)]+\.(?:dmg|zip)\)',first)),4)
            previews=['docs/previews/agent.gif']+['docs/previews/'+key+'.webp' for key in ('mirror','assertions','ocr')]
            self.assertEqual(re.findall(r'!\[.*?\]\((docs/previews/[^)]+)\)',content),previews)
            self.assertIn('android-copilot run-case',content)
            self.assertIn('mirror_press_and_read',content)
            for link in re.findall(r'\]\(([^)]+)\)',content):
                if not link.startswith(('https://','#')):
                    self.assertTrue((root/link.partition('#')[0]).is_file(),link)
