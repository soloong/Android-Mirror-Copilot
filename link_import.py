"""Parse user-selected link examples locally. Never execute or persist file contents."""
import csv
import io
import json
import re
import zlib
from pathlib import Path

MAX_BYTES = 1024 * 1024
MAX_ROWS = 500
COLUMNS = {
    'title': ('title','name','标题','名称','案例名称','案例'),
    'uri': ('uri','url','link','链接','外链','完整链接'),
    'package': ('package','packagename','包名','目标包名'),
    'notes': ('notes','note','description','说明','备注','参数说明'),
    'expected': ('expected','预期结果','预期'),
    'steps': ('steps',),
    'index': ('index','id','编号','序号'),
}
ALIASES = {alias:key for key,names in COLUMNS.items() for alias in names}


def fields(record):
    if not isinstance(record,dict):
        raise ValueError('案例应为对象，需包含 title 和 uri')
    result={}
    for name,value in record.items():
        key=ALIASES.get(name.strip().lower())
        if key is None:
            raise ValueError('不认识字段「'+name[:40]+'」，请对照模板检查列名')
        if key in result:
            raise ValueError('重复字段「'+key+'」，请只保留一列')
        result[key]=value
    return result


def json_cases(text):
    def unique(pairs):
        obj={}
        for key,value in pairs:
            key.encode('utf-8')
            if key in obj:
                raise ValueError('JSON 字段重复「'+key[:40]+'」')
            obj[key]=value
        return obj
    try:
        data=json.loads(text,object_pairs_hook=unique)
    except json.JSONDecodeError as exc:
        raise ValueError(f'JSON 第 {exc.lineno} 行第 {exc.colno} 列格式错误，请检查双引号、逗号和括号（{exc.msg}）') from None
    except RecursionError:
        raise ValueError('JSON 嵌套过深，请使用案例数组') from None
    if isinstance(data,dict):
        if 'cases' in data and len(data)>1:
            raise ValueError('顶层只需 cases 数组，请移除额外字段')
        data=data['cases'] if 'cases' in data else [data]
    if not isinstance(data,list):
        raise ValueError('JSON 应为案例数组或包含 cases 数组的对象')
    for i,record in enumerate(data,1):
        yield f'第 {i} 项',record


def csv_rows(text,delimiter):
    reader=csv.reader(io.StringIO(text,newline=''),delimiter=delimiter,strict=True)
    try:
        while True:
            line=reader.line_num+1
            row=next(reader,None)
            if row is None:
                break
            if any(v.strip() for v in row):
                yield f'第 {line} 行',row
    except csv.Error as exc:
        raise ValueError(f'第 {reader.line_num} 行表格格式错误，请检查引号、换行和单元格长度（{exc}）') from None


def table(rows):
    headers=None
    for where,row in rows:
        if not row:
            continue
        if headers is None:
            headers=[v.strip().lower() for v in row]
            if len(set(headers))!=len(headers):
                raise ValueError(where+'表头重复，请检查列名')
            try:
                keys=fields(dict.fromkeys(headers))
            except ValueError as exc:
                raise ValueError(where+'表头错误 · '+str(exc)) from None
            if 'title' not in keys or 'uri' not in keys:
                raise ValueError(where+'表头缺少「标题」或「链接」，请下载模板')
            continue
        if len(row)>len(headers):
            yield where,ValueError('列数超过表头，含逗号的内容请用双引号包围')
        else:
            yield where,dict(zip(headers,row))


def spreadsheet(data):
    """Read the first worksheet as values. No macros, expressions or external references."""
    import zipfile
    import posixpath
    from xml.etree import ElementTree as ET
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as book:
            if len(book.infolist())>512 or sum(f.file_size for f in book.infolist())>12*1024*1024:
                raise ValueError('工作簿过大，请将案例表另存为 CSV')
            def xml(path):
                if book.getinfo(path).file_size>4*MAX_BYTES:
                    raise ValueError('工作表过大，请拆分或另存为 CSV')
                raw=book.read(path)
                if b'<!' in raw or b'\0' in raw:
                    raise ValueError('工作簿包含不支持的 XML 声明，请另存为 CSV')
                return ET.fromstring(raw)
            def cell_text(node):
                return ''.join(t.text or '' for t in node.iterfind('.//{*}t'))
            shared=[]
            if 'xl/sharedStrings.xml' in book.namelist():
                shared=[cell_text(item) for item in xml('xl/sharedStrings.xml')]
            sheet=xml('xl/workbook.xml').find('./{*}sheets/{*}sheet')
            if sheet is None:
                raise ValueError('没有工作表')
            rel=sheet.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
            target=next(r.attrib['Target'] for r in xml('xl/_rels/workbook.xml.rels')
                        if r.get('Id')==rel and r.get('TargetMode')!='External')
            path=posixpath.normpath(posixpath.join('xl',target)).lstrip('/')
            if not path.startswith('xl/worksheets/'):
                raise ValueError('第一张表不是普通工作表，请把案例移到首张表')
            remaining=2*MAX_BYTES
            for n,row in enumerate(xml(path).iterfind('./{*}sheetData/{*}row'),1):
                where=f"{sheet.get('name','首张表')} 第 {row.get('r',n)} 行"
                values=[]
                for cell in row.findall('{*}c'):
                    addr=cell.get('r','')
                    if not re.fullmatch('[A-Z][0-9]+',addr):
                        raise ValueError(where+' 请只保留模板列')
                    column=ord(addr[0])-65
                    if cell.find('{*}f') is not None or cell.get('t')=='e':
                        raise ValueError(where+' '+addr+' 含公式或错误值，请粘贴为纯文本')
                    v=cell.findtext('{*}v','')
                    if cell.get('t')=='s':
                        if not v.isdecimal() or int(v)>=len(shared):
                            raise ValueError(where+' '+addr+' 文本索引无效')
                        v=shared[int(v)]
                    elif cell.get('t')=='inlineStr':
                        v=cell_text(cell)
                    remaining-=len(v)
                    if remaining<0:
                        raise ValueError('工作表展开后过大，请拆分文件')
                    if not v:
                        continue
                    values.extend(['']*(column+1-len(values)))
                    values[column]=v
                if values:
                    yield where,values
    except (zipfile.BadZipFile,zlib.error,EOFError,ET.ParseError,KeyError,StopIteration,RuntimeError,OSError,LookupError):
        raise ValueError('无法读取 XLSX，请检查文件是否损坏、加密，或另存为 UTF-8 CSV') from None


def validate_uri(raw, *, template=False):
    from urllib.parse import urlsplit, unquote
    if not isinstance(raw,str) or not raw.strip():
        raise ValueError('缺少链接，请填写完整 URI')
    uri=raw.strip()
    if len(uri.encode('utf-8'))>8192:
        raise ValueError('链接超过 8192 字节，请缩短参数')
    if re.search(r'[\s\x00-\x1f\x7f\\]',uri) or re.search(r'%(?![0-9a-fA-F]{2})',uri):
        raise ValueError('链接含空白、反斜杠或错误的百分号编码，空格请写成 %20')
    try:
        parts=urlsplit(uri)
        _=parts.port
    except ValueError:
        raise ValueError('链接主机、IPv6 地址或端口格式错误') from None
    if not parts.scheme:
        raise ValueError('缺少协议头，例如 demo://page?id=1 或 https://example.com')
    if parts.scheme in {'file','content','data','javascript','intent','http','about','blob','vbscript','android.resource'}:
        raise ValueError('不支持此协议，请使用应用自定义协议或 HTTPS')
    if parts.scheme=='https' and (not parts.hostname or '@' in parts.netloc or '%' in parts.netloc):
        raise ValueError('HTTPS 需要有效主机名，不能含账号或密码')
    if not (parts.path or parts.netloc or parts.query):
        raise ValueError('协议后缺少目标路径或参数')
    try:
        decoded=unquote(uri,errors='strict')
    except UnicodeError:
        raise ValueError('链接包含无效 UTF-8 编码，请重新编码参数') from None
    if re.search(r'[\x00-\x1f\x7f]',decoded):
        raise ValueError('链接中含有控制字符或换行')
    missing=bool(re.search(r'<[^>]+>|\{\{[^}]+\}\}',decoded))
    if missing and not template:
        raise ValueError('请先替换链接中的占位符，例如 <id> 或 {{id}}')
    if len(parts.query.split('&'))>100:
        raise ValueError('查询参数不能超过 100 个')
    return missing


def validate_package(package):
    if not isinstance(package,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)+',package) or len(package)>255:
        raise ValueError('目标包名无效，请填写 Android 包名，例如 com.example.app')


def text_cases(text):
    if text.lstrip().startswith('{'):
        yield from json_cases(text)
        return
    lines=((i,line.strip()) for i,line in enumerate(io.StringIO(text,newline=None),1) if line.strip())
    initial=next(lines,None)
    if not initial:
        return
    from itertools import chain
    lines=chain([initial],lines)
    first=initial[1]
    if first.startswith(('[','{')) and not re.match(r'\[.+?\]\(',first):
        yield from json_cases(text)
        return
    if first.startswith('|') and '|' in first[1:]:
        def markdown():
            for i,line in lines:
                cells=[v.strip() for v in line.strip('|').split('|')]
                if all(re.fullmatch(':?-{2,}:?',c) for c in cells):
                    continue
                yield f'第 {i} 行',cells
        yield from table(markdown())
        return
    for sep in ('\t',','):
        if sep in first and first.split(sep)[0].strip('" ').lower() in ALIASES:
            yield from table(csv_rows(text,sep))
            return
    for i,line in lines:
        if line.startswith(('#','\x60\x60\x60')):
            continue
        line=re.sub(r'^[-*] +','',line)
        md=re.fullmatch(r'\[([^\]]+)\]\((\S+)\)',line)
        if md:
            title,uri=md.groups()
        else:
            match=re.fullmatch(r'(?:(.+?)\s+)?([a-zA-Z][\w+.-]*:\S+)',line)
            if not match:
                yield f'第 {i} 行',ValueError('未找到完整链接，请每行写一条 URI，可在前面加标题和空格')
                continue
            title,uri=match.groups()
        yield f'第 {i} 行',dict(title=title or f'链接 {i} · '+uri.split('?',1)[0][:64],uri=uri)


def parse_cases(filename,raw):
    if not raw or len(raw)>MAX_BYTES:
        raise ValueError('文件为空或超过 1 MB，请拆分后再导入')
    suffix=Path(filename).suffix.lower()
    if suffix=='.xlsx':
        rows=table(spreadsheet(raw))
    else:
        if suffix not in ('.json','.csv','.tsv','.txt','.md',''):
            raise ValueError('不支持该文件类型，请另存为 XLSX、CSV、TSV、JSON、Markdown 或纯文本')
        try:
            text=raw.decode('utf-8-sig')
        except UnicodeError:
            raise ValueError('无法读取文件编码，请另存为 UTF-8 文本或 XLSX') from None
        fence=re.fullmatch(r'\s*```(?:json)?\s*([\[{].*[\]}])\s*```\s*',text,re.I|re.S)
        if fence:
            text=fence.group(1)
            suffix='.json'
        if suffix=='.json':
            rows=json_cases(text)
        elif suffix in ('.csv','.tsv'):
            rows=table(csv_rows(text,',' if suffix=='.csv' else '\t'))
        else:
            rows=text_cases(text)
    cases,errors,seen=[],[],set()
    for i,(where,record) in enumerate(rows,1):
        if i>MAX_ROWS:
            raise ValueError('每次最多导入 500 条，请拆分文件')
        try:
            if isinstance(record,ValueError):
                raise record
            item=fields(record)
            for key,label,size in [('title','标题',120),('uri','链接',8192),('package','包名',255),('notes','说明',4096),('expected','预期结果',2048)]:
                value=item.get(key,'')
                if not isinstance(value,str) or len(value)>size or '\x00' in value:
                    raise ValueError(f'{label}应为不超过 {size} 字的文本')
                value.encode('utf-8')
                item[key]=value.strip()
            title,uri,pkg=item['title'],item['uri'],item['package']
            if not title:
                raise ValueError('缺少标题，请填写 title 或「标题」列')
            placeholders=validate_uri(uri,template=True)
            if pkg:
                validate_package(pkg)
            if 'steps' in item:
                verify_plan(title,item['steps'])
            identity=(title,uri,pkg,item['expected'],item['notes'],json.dumps(item.get('steps'),sort_keys=True))
            if identity in seen:
                raise ValueError('案例重复，已保留第一条')
            seen.add(identity)
            cases.append(dict(title=title,uri=uri,package=pkg,notes=item['notes'].replace('\\n','\n'),
                              expected=item['expected'],placeholders=placeholders,source=where))
            if 'steps' in item:
                cases[-1]['steps']=item['steps']
        except (ValueError,RecursionError) as exc:
            errors.append(where+' · '+str(exc)[:300])
    if not cases and not errors:
        raise ValueError('没有发现案例，请在表头下添加内容，或每行粘贴一条链接')
    return dict(cases=cases,errors=errors)


def verify_plan(title,steps):
    import vision
    if not isinstance(title,str) or not title.strip() or len(title)>100 or not title.isprintable():
        raise ValueError('验证用例需要 1–100 字的单行标题')
    if not isinstance(steps,list) or not 1<=len(steps)<=10:
        raise ValueError('steps 应包含 1–10 个步骤，没有可验证条件时请省略 steps')
    if len(json.dumps(steps,ensure_ascii=False).encode('utf-8'))>64000:
        raise ValueError('断言内容超过 64 KB，请拆分用例')
    total=0
    for i,step in enumerate(steps,1):
        try:
            prepared=vision.prepare(step)
            for condition in prepared['conditions']:
                if condition['op'] not in ('ocr','ui','mirror_find_color'):
                    raise ValueError('导入只接受 OCR、控件和颜色断言，不接受会话引用或二进制模板')
        except (ValueError,TypeError,KeyError) as exc:
            raise ValueError(f'steps 第 {i} 步 · {exc}') from None
        total+=step.get('timeout_ms',3000)
    if total>30000:
        raise ValueError('验证总等待不能超过 30 秒，请缩短 timeout_ms')
    return dict(title=title,steps=steps)


def material(kind,raw):
    """Extract only the local text the user can review before copying."""
    if kind=='xlsx':
        lines=[]
        remaining=60001
        for where,row in spreadsheet(raw):
            line=where+' | '+'\t'.join(row)
            remaining-=len(line)+1
            if remaining<0:
                raise ValueError('资料超过 6 万字，请拆分')
            lines.append(line)
            if len(lines)>500:
                raise ValueError('表格超过 500 行，请拆分')
        value='\n'.join(lines)
    elif kind=='docx':
        import zipfile
        from xml.etree import ElementTree as ET
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as book:
                if book.getinfo('word/document.xml').file_size>4*1024*1024:
                    raise ValueError('正文过大，请拆分或粘贴关键段落')
                xml=book.read('word/document.xml')
            if b'<!' in xml or b'\0' in xml:
                raise ValueError('不支持此 XML 声明，请粘贴正文')
            root=ET.fromstring(xml)
            value='\n'.join(''.join(node.text or '' for node in p.iterfind('.//{*}t'))
                            for p in root.iterfind('.//{*}p'))
        except (zipfile.BadZipFile,zlib.error,EOFError,KeyError,ET.ParseError,RuntimeError,OSError,LookupError):
            raise ValueError('无法读取 DOCX，请检查是否损坏或加密，也可直接粘贴正文') from None
    else:
        try:
            value=raw.decode('utf-8-sig')
        except UnicodeError:
            raise ValueError('请另存为 UTF-8，或复制文档中的文本') from None
    if '\x00' in value or not value.strip() or len(value)>60000:
        raise ValueError('材料需为 1–60000 字的可读文本，可只粘贴关键部分')
    return value
