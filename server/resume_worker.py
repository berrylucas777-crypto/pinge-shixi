"""Bounded, disposable document reader. stdin bytes in, whitelisted JSON out."""
import base64
from io import BytesIO
import json
import re
import sys
from zipfile import ZipFile
from defusedxml.ElementTree import fromstring

MAX_FILE = 6 * 1024 * 1024
MAX_TEXT = 24000
OFFICE = {
    'docx': ('word/document.xml', 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'),
    'pptx': ('ppt/presentation.xml', 'http://schemas.openxmlformats.org/drawingml/2006/main'),
}
CONTACT = re.compile(r'(?i)[\w.%+-]+@[\w.-]+\.[a-z]{2,}|(?:https?://|www\.)\S+|(?<!\d)(?:\+?86[ -]?)?1[3-9](?:[ -]?\d){9}(?!\d)|(?<!\d)\d{15,18}[\dX]?(?!\w)|(?:微信(?:号)?|电话|手机号|住址|地址|身份证|wechat|wxid|邮箱|小红书号)\s*[:：=]\s*[^\s，,。；;]+')
HEADING = re.compile(r'^(?:教育背景|工作经历|实习经历|项目经[历验]|项目实践|技能|专业能力|创业经历|比赛经历|work experience|projects|skills)', re.I)
GOAL = re.compile(r'^(?:求职意向|意向岗位|目标岗位|期望职位|想找|希望从事|career objective)', re.I)
ACTION = re.compile(r'做过|主导|搭建|设计|实现|参与|负责|整理|推动|构建|开发|建立|复盘|负责过|built|developed|designed|implemented|led\b', re.I)


def office(data, fmt):
    root, ns = OFFICE[fmt]
    with ZipFile(BytesIO(data)) as archive:
        files = archive.infolist()
        if len(files) > 1400 or sum(f.file_size for f in files) > 45 * 1024**2 or root not in archive.namelist():
            raise ValueError('文档结构无效或展开后太大，请另存为文字版。')
        parts = [root] if fmt == 'docx' else sorted(
            (n for n in archive.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)),
            key=lambda n: int(re.search(r'\d+', n)[0]))[:30]
        paragraphs = []
        for path in parts:
            if archive.getinfo(path).file_size > 6 * 1024**2:
                raise ValueError('单页内容太大，请缩短文档。')
            node = fromstring(archive.read(path), forbid_dtd=True)
            for para in node.iter('{%s}p' % ns):
                paragraphs.append(''.join(t.text or '' for t in para.iter('{%s}t' % ns)))
        return '\n'.join(paragraphs)[:MAX_TEXT]


def preview_text(raw):
    from .project_tags import GROUPS, labels_in_text
    # Resume data is processed in this short-lived interpreter, never in a shared text cache.
    lines, in_goal = [], False
    for line in raw.splitlines():
        line = ' '.join(line.split()).strip(' ●•·\t')
        if GOAL.search(line):
            in_goal = True
            continue
        if HEADING.search(line) or ACTION.match(line):
            in_goal = False
        if not line or in_goal:
            continue
        clean = CONTACT.sub('', line).strip(' /|｜·-：:，,')
        if clean:
            lines.append(clean)
    cleaned = '\n'.join(lines)[:MAX_TEXT]
    if len(cleaned.strip()) < 8:
        raise ValueError('没有读到足够的正文。扫描版请选择豆包 AI 识别，也可以粘贴项目经历。')
    supported = set().union(*(labels_in_text(line)[0] for line in lines))
    tags = [label for opts in GROUPS.values() for label in opts if label in supported][:24]
    candidates = [s.strip() for ln in lines for s in re.split(r'[。！？]|(?<=\.)\s+', ln) if 9 <= len(s.strip()) and ACTION.search(s)]
    summary = '。'.join(dict.fromkeys(s[:145] for s in candidates[:3]))[:450]
    if not summary:
        summary = next((ln[:180] for ln in lines if len(ln) >= 9 and labels_in_text(ln)[0]), '')
    return {'text': cleaned, 'tags': tags, 'summary': summary}


def pdf_content(data, vision):
    import pypdfium2 as pdfium
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        if 'password' in str(exc).lower():
            raise ValueError('请先移除 PDF 打开密码，再导入。') from None
        raise
    try:
        chunks = []
        for i in range(min(len(pdf), 20)):
            page = pdf[i]
            try:
                txt = page.get_textpage()
                try:
                    chunks.append(txt.get_text_bounded()[:MAX_TEXT])
                finally:
                    txt.close()
            finally:
                page.close()
            if sum(map(len, chunks)) >= MAX_TEXT:
                break
        text = '\n'.join(chunks)[:MAX_TEXT]
        if not vision or len(re.findall(r'[a-zA-Z\u3400-\u9fff]', text)) >= 12:
            return preview_text(text)
        images = []
        for i in range(min(len(pdf), 3)):
            page = pdf[i]
            try:
                width, height = page.get_size()
                if min(width,height) <= 0:
                    continue
                bitmap = page.render(scale=min(2.4, 1800 / max(width,height)))
                try:
                    img = bitmap.to_pil().convert('RGB')
                finally:
                    bitmap.close()
                lo, hi = img.convert('L').getextrema()
                if hi - lo < 12:
                    continue
                output = BytesIO()
                img.save(output, 'JPEG', quality=82)
                images.append(base64.b64encode(output.getvalue()).decode('ascii'))
            finally:
                page.close()
        if not images:
            raise ValueError('没有读到可识别的正文，请检查文件或粘贴项目经历。')
        return {'images': images, 'notice': '扫描版按图片识别，最多读取前三页。'}
    finally:
        pdf.close()


def read(data, fmt, vision=False):
    if not data or len(data) > MAX_FILE:
        raise ValueError('文件为空或超过 6 MB。')
    if fmt in ('jpg','jpeg','png'):
        from PIL import Image, ImageOps
        with Image.open(BytesIO(data)) as img:
            if img.format != ('PNG' if fmt == 'png' else 'JPEG') or img.width * img.height > 18_000_000:
                raise ValueError('图片格式不符或尺寸过大。')
            img.thumbnail((2400,2400))
            clean = ImageOps.exif_transpose(img).convert('RGB')
            out = BytesIO()
            clean.save(out, 'JPEG', quality=85)
            return {'images': [base64.b64encode(out.getvalue()).decode('ascii')]}
    if fmt in OFFICE:
        txt = office(data, fmt)
    elif fmt == 'pdf' and data.startswith(b'%PDF-'):
        return pdf_content(data, vision)
    elif fmt == 'txt' and b'\0' not in data:
        try:
            txt = data.decode('utf-8-sig')
        except UnicodeDecodeError:
            txt = data.decode('gb18030')
    else:
        raise ValueError('文件类型未支持，或扩展名与正文不符。')
    return preview_text(txt[:MAX_TEXT])


if __name__ == '__main__':
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (7, 8))
        if sys.platform.startswith('linux'):
            resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
    try:
        result = read(sys.stdin.buffer.read(MAX_FILE + 1), sys.argv[1], sys.argv[2:3] == ['ai'])
    except ValueError as exc:
        # Only our own fixed, user-friendly messages may leave the worker.
        msg = str(exc)
        result = {'error': msg if msg.startswith(('文档结构','单页内容','没有读到','文件为空','图片格式','请先移除','文件类型')) else '无法读取，请检查文件或另存为文字版。'}
    except Exception:
        result = {'error': '无法读取，请检查文件或另存为文字版。'}
    sys.stdout.write(json.dumps(result,ensure_ascii=False))
