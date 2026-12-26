import io
import json
import unittest
import zipfile
import link_import as links


def archive(files):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name,content in files.items():
            z.writestr(name,content)
    return buf.getvalue()


class LinkImportTest(unittest.TestCase):
    def test_text(self):
        for row in ['[详情](demo://item)','详情 demo://item','标题,链接\n详情,demo://item',
                    '|标题|链接|\n|---|---|\n|详情|demo://item|']:
            self.assertEqual(links.parse_cases('a.txt',row.encode())['cases'][0]['title'],'详情')

    def test_model(self):
        case=dict(title='详情',package='com.example.app',uri='https://example.com/p?a=1&a=%20#top',expected='详情',
                  steps=[dict(conditions=[dict(ocr='详情'),dict(ui='详情',field='text'),
                        dict(color='#66AAFF',box=[0,0,120,40],tolerance=12,min_pixels=15)])])
        cases=[case,dict(case,expected='更多',steps=[dict(conditions=[dict(ocr='更多')])]),case,None,
               dict(case,steps=[dict(command='bad')]),dict(case,uri='javascript:bad')]
        result=links.parse_cases('a.txt',('\x60\x60\x60json\n'+json.dumps(dict(cases=cases))+'\n\x60\x60\x60').encode())
        self.assertEqual(len(result['cases']),2,result['errors'])
        self.assertEqual(len(result['errors']),4)
        self.assertEqual(result['cases'][0]['steps'],case['steps'])
        with self.assertRaisesRegex(ValueError,'第 1 行'):
            links.parse_cases('a.txt',b'{"cases":[')
        for uri in ['http://example.com','file:///tmp','https://','demo://item?id=%XZ','demo://item?id={{id}}']:
            with self.assertRaises(ValueError):
                links.validate_uri(uri)

    def test_office(self):
        doc=archive({'word/document.xml':'<doc><p><r><t>预期结果</t></r></p></doc>'})
        self.assertEqual(links.material('docx',doc),'预期结果')
        files={'xl/workbook.xml':'<book xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="案例" r:id="one"/></sheets></book>',
               'xl/_rels/workbook.xml.rels':'<rels><rel Id="one" Target="worksheets/a.xml"/></rels>',
               'xl/worksheets/a.xml':'<sheet><sheetData><row><c r="A1"><v>标题</v></c><c r="B1"><v>链接</v></c></row><row><c r="A2" t="inlineStr"><is><t>详情</t></is></c><c r="B2"><v>demo://detail</v></c></row></sheetData></sheet>'}
        self.assertIn('详情',links.material('xlsx',archive(files)))
        self.assertEqual(links.parse_cases('a.xlsx',archive(files))['cases'][0]['uri'],'demo://detail')
        files['xl/worksheets/a.xml']=files['xl/worksheets/a.xml'].replace('<v>标题','<f/><v>标题')
        with self.assertRaisesRegex(ValueError,'公式'):
            links.material('xlsx',archive(files))
