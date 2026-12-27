"""Local-only helpers for Weibo favorites. No browser operations."""
from __future__ import annotations

import argparse
import base64
from collections import Counter, defaultdict
import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote

DEFAULT_GROUPS = ('学习与工具', '职场与生活', '阅读与影音', '家庭与健康', '其他')
HERE = Path(__file__).resolve().parent
HEAD = ['分类', '内容摘要', '处理方式', '原微博', '形式', '发布日期', '博主',
        '收藏内容', '微博标签', '配文节选（转发优先显示原文）', '微博编号']
CHOICES = ['待处理', '保留微博收藏', '取消收藏', '归档到 Obsidian 后取消收藏', '归档到 Obsidian 并保留收藏']
URL = r'https://weibo\.com/[0-9]+/[a-zA-Z0-9]+'
SOURCE = re.compile(r'\[(?:微博原文|查看原帖)\]\((' + URL + r')\)')
ENTRY = re.compile(r'^\|\s*\[(.+?)\]\((' + URL + r')\)\s*\|(.+)$')
STATUS = re.compile(r'(?mi)^(?:归档状态\s*[:：]\s*["\x27]?|>\s*\[!\w+\][+-]?\s*[^\n]{0,30})(?:待补|未完成|正文未收录|原文缺失|关键图缺失)')
LINK = re.compile(r'(?i)=HYPERLINK\(\s*"(' + URL + r')"\s*[,;]\s*"[^"]*"\s*\)')


def report(**kw):
    print(json.dumps(kw, ensure_ascii=False, separators=(',', ':')))


def write(path, value):
    if path:
        with path.open('x', encoding='utf-8') as out:
            json.dump(value, out, ensure_ascii=False, indent=1)
            out.write('\n')


def clean(val):
    return '' if val is None else str(val).strip()


def from_cell(val):
    # Undo only the text guard used by review.mjs for names that look like formulas.
    return re.sub(r'^\u200b(?=[=+\-@])', '', clean(val))


def identity(r):
    url = clean(r.get('url'))
    key = clean(r.get('key'))
    if url != r.get('url') or not re.fullmatch(URL, url) or (key and key != url.rsplit('/', 1)[1]):
        return ''
    return url.rsplit('/', 1)[1]


def get_rows(path):
    obj = json.loads(path.read_text(encoding='utf-8-sig'))
    rows = obj.get('new') if isinstance(obj, dict) else obj
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError('输入需要 JSON 数组或包含 new 数组的查重结果')
    return rows


def initialize(vault, groups):
    if vault.exists():
        raise ValueError('目标已存在。已有库请用 index，新建时指定未占用的子目录')
    groups = [v.strip() for v in groups]
    if (len({v.casefold() for v in groups}) != len(groups)
            or any(not re.fullmatch(r"[\w ·&-]{1,48}", v) for v in groups)):
        raise ValueError('分类名称需唯一，使用文字、数字、空格、&、· 或短横线')
    vault.mkdir(parents=True)
    for folder in ['分类','笔记','附件']:
        (vault/folder).mkdir()
    first = '[[01 微博收藏速查|按问题查找]]\n\n'
    for group in groups:
        first += f'- [[微博 · {group}|{group}]]\n'
        body = ('[[00 微博收藏索引|收藏首页]]\n\n## 笔记\n\n## 视频与原帖\n\n'
                '| 标题 | 用途 | 形式或时长 | 发布者 · 日期 |\n| --- | --- | --- | --- |\n')
        (vault/'分类'/f'微博 · {group}.md').write_text(body, encoding='utf-8')
    (vault/'00 微博收藏索引.md').write_text(first, encoding='utf-8')
    (vault/'01 微博收藏速查.md').write_text('[[00 微博收藏索引|收藏首页]]\n\n## 按问题查找\n', encoding='utf-8')
    report(已创建分类=groups)


def scan(vault):
    groups = sorted((vault/'分类').glob('微博 · *.md'))
    notes = list((vault/'笔记').rglob('*.md'))
    if not groups or not (vault/'笔记').is_dir() or not (vault/'00 微博收藏索引.md').is_file():
        raise ValueError('未识别收藏目录，请核对 --vault。新库请先用 init 初始化独立子目录')
    by_stem = defaultdict(list)
    records = {}
    issues = []
    images = Counter(f.name for f in (vault/'附件').rglob('*') if f.is_file())
    categories = []

    def add(url, style, file, group, reasons):
        k = url.rsplit('/', 1)[-1]
        if k in records:
            old = records[k]
            old['issues'].append('重复编号或原帖冲突')
            issues.append({'key': k, 'path': str(file.relative_to(vault)), 'reason': '重复来源'})
            return
        records[k] = dict(url=url, group=group, path=str(file.relative_to(vault)),
                          kind=style, issues=reasons)

    for file in groups:
        group = file.stem.split(' · ', 1)[1]
        categories.append(group)
        section = ''
        for line in file.read_text(encoding='utf-8').splitlines():
            if line.startswith('## '):
                section = line[3:].strip()
            ref = re.match(r'^- \[\[([^|#\]]+)', line)
            if ref:
                by_stem[Path(ref[1]).name.removesuffix('.md')].append(group)
            if section != '视频与原帖' or not line.startswith('| ['):
                continue
            m = ENTRY.match(line)
            if not m:
                issues.append({'path': file.name, 'reason': '入口格式不明'})
                continue
            title, url, tail = m.groups()
            cells = re.split(r'(?<!\\)\|', tail.rstrip().rstrip('|'))
            ok = (title.strip() and len(cells) == 3 and all(c.strip() for c in cells)
                  and re.search(r'.+\s*·\s*\d{4}-\d\d?-\d\d?', cells[-1])
                  and '待补' not in line)
            add(url, '入口', file, group, [] if ok else ['核对入口字段'])
    stems = Counter(f.stem for f in notes)
    for stem in by_stem.keys() - stems.keys():
        issues.append({'path': stem, 'reason': '分类页有链接但未找到笔记'})
    for file in notes:
        body = file.read_text(encoding='utf-8')
        urls = set(SOURCE.findall(body[:1200]))
        if len(urls) != 1:
            issues.append({'path': str(file.relative_to(vault)), 'reason': '原帖地址缺失或不唯一'})
            continue
        url = next(iter(urls))
        group = by_stem.get(file.stem, [])
        bad = []
        if len(group) != 1 or stems[file.stem] != 1:
            bad.append('分类链接缺失或重复')
        if STATUS.search(body):
            bad.append('待补正文或配图')
        if not SOURCE.sub('', body).strip():
            bad.append('仅有来源链接')
        for piece in re.findall(r'\]\(([^)\n]*附件/[^)\n]+)\)', body):
            rel = unquote(piece.split('#', 1)[0].strip('<>'))
            if '://' in rel:
                continue
            image = (file.parent / rel).resolve()
            if not image.is_relative_to((vault/'附件').resolve()) or not image.is_file():
                bad.append('附件路径待核')
                break
        for pic in re.findall(r'!\[\[([^\]|#]+)', body):
            path = Path(pic)
            if (len(path.parts) > 1 and '附件' in path.parts):
                target = (vault / Path(*path.parts[path.parts.index('附件'):])).resolve()
                present = target.is_relative_to((vault/'附件').resolve()) and target.is_file()
            else:
                present = images[path.name] == 1
            if not present:
                bad.append('嵌入附件待核')
                break
        add(url, '笔记', file, group[0] if group else '', bad)
    contents = (vault/'00 微博收藏索引.md').read_text(encoding='utf-8')
    categories.sort(key=lambda g: contents.find('[[微博 · ' + g))
    return records, categories, issues


def describe(index):
    return Counter('待核' if x['issues'] else x['kind'] for x in index.values())


def fingerprint(r):
    return tuple(' '.join(clean(r.get(f)).split()) for f in ('excerpt', 'author', 'date', 'form', 'type'))


def diff(args, index, issues):
    rows = get_rows(args.input)
    previous = {}
    for item in (get_rows(args.previous) if args.previous else []):
        k = identity(item)
        if k:
            previous[k] = None if k in previous else item
    out = {'new': [], 'review': [], 'skipped': [], 'inventoryIssues': issues}
    seen = defaultdict(list)
    conflicts = set()
    for pos, r in enumerate(rows, 1):
        key = identity(r)
        if not key:
            conflicts.add(clean(r.get('key')))
            if re.fullmatch(URL, clean(r.get('url'))):
                conflicts.add(clean(r['url']).rsplit('/', 1)[1])
            reason = '仅手机可见' if r.get('mobile') else '编号或直链待核'
            out['review'].append(dict(r, reason=reason, row=pos))
            continue
        seen[key].append(dict(r, key=key))
    repeats = 0
    for key, batch in seen.items():
        r = batch[0]
        old = index.get(key)
        prev = previous.get(key)
        reason = None
        if key in conflicts:
            reason = '同编号信息冲突'
        elif any(v.get('mobile') for v in batch):
            reason = '仅手机可见'
        elif any(v.get('issue') for v in batch):
            reason = '访问或来源待核'
        elif any(v['url'] != r['url'] or fingerprint(v) != fingerprint(r) for v in batch):
            reason = '同编号信息冲突'
        elif (old and old['url'] != r['url']) or (key in previous and (not prev or prev['url'] != r['url'])):
            reason = '历史直链或编号冲突'
        elif old and old['issues']:
            reason = '已有待核记录'
        elif any(v.get('changed') for v in batch) or (prev and fingerprint(prev) != fingerprint(r)):
            reason = '来源有变'
        elif old or prev:
            out['skipped'].append({'key': key, 'url': r['url'], 'reason': old['kind'] if old else '已有筛选记录'})
        else:
            out['new'].append(r)
        if reason:
            out['review'].append(dict(r, reason=reason, count=len(batch), mobile=any(bool(v.get('mobile')) for v in batch)))
        repeats += len(batch) - 1
    write(args.out, out)
    report(输入=len(rows), 新增=len(out['new']), 重复行=repeats, 已记录=len(out['skipped']),
           暂留=Counter(r['reason'] for r in out['review']), 索引异常=len(issues))


def peek(args):
    obj = json.loads(args.input.read_text(encoding='utf-8-sig'))
    if args.section == 'new' and isinstance(obj, list):
        rows = obj
    else:
        rows = obj[args.section]
    if args.route:
        rows = [r for r in rows if r.get('route') == args.route or r.get('reason') == args.route]
    for r in rows[args.start:args.start+args.limit]:
        if args.section == 'new':
            fields = ('key','group','title','author','form','excerpt')
        else:
            fields = ('row','key','title','route','reason','url','saved')
        print(json.dumps([clean(r.get(f))[:96 if f=='excerpt' else 180] for f in fields],
                         ensure_ascii=False, separators=(',', ':')))


def label(args, cats):
    rows = get_rows(args.input)
    updates = {}
    for path in args.labels:
        for item in json.loads(path.read_text(encoding='utf-8-sig')):
            key, group, title = item
            if key in updates or group not in cats or not clean(title):
                raise ValueError('编号重复、分类不在索引中或摘要为空')
            updates[key] = (group, clean(title))
    count = len(updates)
    for r in rows:
        k = identity(r)
        if k in updates:
            r['group'], r['title'] = updates.pop(k)
        if not k or r.get('group') not in cats or not clean(r.get('title')):
            raise ValueError('仍有未核实标题、分类或原帖的新增记录')
    if updates:
        raise ValueError('标签文件有本批之外的编号')
    write(args.out, rows)
    report(可出表=len(rows), 本次标注=count)


def sheet(args, cats):
    rows = get_rows(args.input)
    if not rows:
        raise ValueError('没有新增，无需出表')
    used = set()
    data = []
    for i, r in enumerate(rows, 1):
        k = identity(r)
        title = clean(r.get('title'))
        g = clean(r.get('group'))
        if (not k or k in used or r.get('issue') or r.get('mobile') or r.get('reason')
                or g not in cats or not title):
            raise ValueError('请核对第 %d 条的直链、重复编号、可见性、分类与标题' % i)
        used.add(k)
        day = clean(r.get('date'))[:10]
        if day:
            parsed = datetime.date.fromisoformat(day)
            if args.out.suffix.lower() == '.xlsx':
                day = (parsed - datetime.date(1899, 12, 30)).days
        data.append([g, title, CHOICES[0], r['url'], clean(r.get('form')), day or None,
                     clean(r.get('author')), clean(r.get('type')), clean(r.get('tag')),
                     clean(r.get('excerpt'))[:240], k])
    data.sort(key=lambda row: cats.index(row[0]))
    payload = dict(rows=data, headers=HEAD, choices=CHOICES)
    if args.out.suffix.lower() == '.html':
        template = (HERE/'review.html').read_text(encoding='utf-8')
        data64 = base64.b64encode(json.dumps(payload,ensure_ascii=False).encode()).decode('ascii')
        with args.out.open('x', encoding='utf-8') as dest:
            dest.write(template.replace('__REVIEW_DATA__', data64))
    elif args.out.suffix.lower() == '.xlsx':
        export_xlsx(args, payload)
    else:
        raise ValueError('筛选表需要 .html 或 .xlsx 后缀')
    report(筛选行=len(data), 分类=len(set(x[0] for x in data)), 初始状态=CHOICES[0])


def export_xlsx(args, payload):
    if not args.node_dir:
        raise ValueError('Excel 扩展需 --node-dir 指向已有 Node 与 @oai/artifact-tool 的运行时，或将输出改为 .html')
    args.node_dir = args.node_dir.resolve()
    if not (args.node_dir/'node_modules/@oai/artifact-tool').is_dir():
        raise ValueError('未找到 Excel 扩展依赖，请使用 .html 输出')
    with tempfile.TemporaryDirectory(prefix='wb-review-') as temp:
        folder = Path(temp)
        (folder/'node_modules').symlink_to(args.node_dir/'node_modules', target_is_directory=True)
        js = shutil.copyfile(Path(__file__).with_name('review.mjs'), folder/'review.mjs')
        write(folder/'in.json', payload)
        proc = subprocess.run([str(args.node_dir/'bin/node'), str(js)], cwd=temp,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if proc.returncode:
            hint = next((l[:180] for l in proc.stderr.splitlines() if 'Error:' in l and len(l)<400), '检查 Node 和 @oai/artifact-tool')
            raise ValueError('出表验证未通过，未写入目标文件。' + hint)
        with (folder/'review.xlsx').open('rb') as src, args.out.open('xb') as dst:
            shutil.copyfileobj(src, dst)


def read_sheet(path):
    if path.suffix.lower() == '.json':
        obj = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(obj,dict) or obj.get('format')!='weibo-review-v1' or not isinstance(obj.get('rows'),list):
            raise ValueError('请选择从筛选页导出的决定文件')
        for n, row in enumerate(obj['rows'],2):
            if not isinstance(row,dict):
                raise ValueError('无法识别决定文件中的行')
            fields = {k:clean(row.get(k)) for k in ('key','url','group','title','author','choice')}
            fields['choice'] = fields['choice'] or CHOICES[0]
            yield dict(row=n, **fields)
        return
    if path.suffix.lower() != '.xlsx':
        raise ValueError('只接受决定 JSON 或受信任的 XLSX 文件')
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        lines = book['收藏筛选'].iter_rows(max_col=len(HEAD), values_only=True)
        if list(next(lines, [])) != HEAD:
            raise ValueError('表头已变化，先核对最新版本及列含义')
        for n, row in enumerate(lines, 2):
            if not any(clean(val) for val in row):
                continue
            g, title, action, raw, form, day, author, typ, tag, excerpt, key = row
            raw = clean(raw)
            match = LINK.fullmatch(raw)
            url = match[1] if match else raw
            yield dict(row=n, key=clean(key), url=url, group=clean(g), title=from_cell(title),
                       author=from_cell(author), choice=clean(action) or CHOICES[0])
    finally:
        book.close()


def plan(args, index, cats, issues):
    rows = list(read_sheet(args.input))
    base = defaultdict(list)
    if args.base:
        for r in get_rows(args.base):
            base[identity(r)].append(r)
    if not rows:
        raise ValueError('没有可核对的记录')
    n_ids = Counter(r['key'] for r in rows)
    missing = sorted(k for k in base if k and k not in n_ids)
    n_urls = Counter(r['url'] for r in rows)
    for r in rows:
        k, a = r['key'], r['choice']
        old = index.get(k)
        route, why = '暂留', ''
        if not k or identity(r) != k or not r['title'] or r['group'] not in cats:
            why = '编号、地址、分类或标题待核'
        elif n_ids[k] != 1 or n_urls[r['url']] != 1:
            why = '重复行或决定冲突'
        elif args.base and (len(base[k]) != 1 or any(clean(base[k][0].get(field)) != r[field]
                                                     for field in ('url', 'title', 'group', 'author'))
                            or any(base[k][0].get(f) for f in ('mobile', 'issue', 'reason'))):
            why = '与出表底稿不符'
        elif a not in CHOICES:
            why = '未知选择'
        elif a in CHOICES[:2]:
            route = a
        elif old and old['url'] != r['url']:
            why = '与库内原帖冲突'
        elif old and old['issues']:
            why = '、'.join(old['issues'])
        elif a == CHOICES[2]:
            route = '直接取消候选'
        elif not old:
            route = '需归档'
        elif a == CHOICES[4]:
            route = '复核归档并保留'
        else:
            route = '复核归档后再判定'
        r.update(route=route, reason=why, saved=old['path'] if old else '', kind=old['kind'] if old else '')
    write(args.out, dict(rows=rows, inventoryIssues=issues, missing=missing))
    report(行数=len(rows), 底稿缺行=len(missing), 选择=Counter(r['choice'] if r['choice'] in CHOICES else '未知' for r in rows),
           下一步=Counter(r['route'] for r in rows), 索引异常=len(issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vault', type=Path, help='指向微博收藏子目录')
    sub = parser.add_subparsers(required=True, dest='cmd')
    init = sub.add_parser('init', help='在新目录创建空白分类和索引')
    init.add_argument('--groups', nargs='+', default=DEFAULT_GROUPS)
    guide = sub.add_parser('guide', help='只看相关方法章节')
    guide.add_argument('sections', nargs='+', choices=list('123456'))
    snippets = sub.add_parser('peek', help='分段读新内容、待核项或计划')
    snippets.add_argument('input', type=Path)
    snippets.add_argument('--section', choices=['new','review','rows'], default='new')
    snippets.add_argument('--route')
    snippets.add_argument('--start', type=int, default=0)
    snippets.add_argument('--limit', type=int, choices=range(1, 51), default=20, metavar='1..50')
    for cmd in ['index', 'diff', 'label', 'sheet', 'plan']:
        subp = sub.add_parser(cmd)
        if cmd != 'index':
            subp.add_argument('input', type=Path)
        subp.add_argument('--out', type=Path, required=cmd in ('diff', 'label', 'sheet'))
        if cmd == 'diff':
            subp.add_argument('--previous', type=Path)
        elif cmd == 'label':
            subp.add_argument('labels', type=Path, nargs='+')
        elif cmd == 'sheet':
            subp.add_argument('--node-dir', type=Path, help='可选 Excel 扩展运行时根目录')
        elif cmd == 'plan':
            subp.add_argument('--base', type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == 'peek':
        if args.start < 0:
            parser.error('--start 应从 0 开始')
        peek(args)
        return
    if args.cmd == 'guide':
        text = (HERE.parent/'references/guide.md').read_text(encoding='utf-8')
        sections = {s[3]:s for s in re.split(r'(?m)(?=^## [1-6] )', text) if s.startswith('## ')}
        print('\n'.join(sections[s].strip() for s in args.sections))
        return
    if not args.vault:
        parser.error('请在子命令前指定 --vault 指向微博收藏子目录')
    if args.cmd == 'init':
        initialize(args.vault, args.groups)
        return
    if args.out and args.out.exists():
        raise ValueError('输出已存在，请保留原件并选用新文件名')
    idx, cats, issues = scan(args.vault)
    if args.cmd == 'index':
        write(args.out, dict(records=idx, categories=cats, inventoryIssues=issues))
        report(唯一编号=len(idx), 初检=describe(idx), 分类=cats, 索引异常=len(issues))
    elif args.cmd == 'diff':
        diff(args, idx, issues)
    elif args.cmd == 'label':
        label(args, cats)
    elif args.cmd == 'sheet':
        sheet(args, cats)
    elif args.cmd == 'plan':
        plan(args, idx, cats, issues)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, ImportError) as e:
        sys.exit('停止，未操作微博。' + str(e))
