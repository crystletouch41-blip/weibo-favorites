"""Run with python3 -B tests/smoke.py from an unmodified checkout."""
from pathlib import Path
import base64
import json
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WB = ROOT / 'skills/weibo-favorites/scripts/wb.py'
DEMO = ROOT / 'examples/demo.json'


def run(*args, ok=True):
    p = subprocess.run([sys.executable, '-B', str(WB), '--vault', 'archive', *map(str,args)],
                       capture_output=True, text=True, cwd=work)
    if (p.returncode == 0) != ok:
        raise AssertionError((args, p.stderr[:180]))
    return p.stdout


def save(name, data):
    (work/name).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')


def load(name):
    return json.loads((work/name).read_text(encoding='utf-8'))


with tempfile.TemporaryDirectory() as scratch:
    work = Path(scratch)
    run('init')
    run('init', ok=False)
    run('guide', '1', '5')
    assert json.loads(run('index'))['唯一编号'] == 0
    counts = json.loads(run('diff', DEMO, '--out', 'delta.json'))
    assert counts['输入']==5 and counts['新增']==3 and counts['重复行']==1
    assert counts['暂留']=={'仅手机可见':1}
    run('sheet','delta.json','--out','review.html')
    run('sheet','delta.json','--out','review.html',ok=False)
    page=(work/'review.html').read_text(encoding='utf-8')
    data=json.loads(base64.b64decode(re.search(r"atob\('([^']+)'\)",page)[1]))
    assert len(data['rows'])==3 and len(data['choices'])==5
    assert 'DemoA' not in page
    rows=[dict(zip(('group','title','choice','url','form','date','author','type','tag','excerpt','key'),r)) for r in data['rows']]
    for row,choice in zip(rows,[3,4,1]):
        row['choice']=data['choices'][choice]
    save('choices.json',dict(format='weibo-review-v1',rows=rows))
    plan=['plan','choices.json','--base','delta.json']
    r=json.loads(run(*plan))
    assert r['下一步']=={'需归档':2,'保留微博收藏':1}
    category=work/'archive/分类/微博 · 学习与工具.md'
    category.write_text('- [[test|样例]]\n'+category.read_text(encoding='utf-8'),encoding='utf-8')
    note=work/'archive/笔记/test.md'
    note.write_text('[微博原文](https://weibo.com/0/DemoA)\n> [!warning] 待补\n',encoding='utf-8')
    assert json.loads(run(*plan))['下一步']['暂留']==1
    note.write_text('[微博原文](https://weibo.com/0/DemoA)\n关键步骤已整理。',encoding='utf-8')
    assert json.loads(run(*plan))['下一步']['复核归档后再判定']==1
    rows[1]['url']='https://weibo.com.example.invalid/0/DemoB'
    rows.append(rows[0])
    save('conflict.json',dict(format='weibo-review-v1',rows=rows))
    assert json.loads(run('plan','conflict.json','--base','delta.json'))['下一步']['暂留']==3
    batch=[dict(rows[0],key='T'+str(i),url='https://weibo.com/0/T'+str(i),
                excerpt='</script><img src=x>') for i in range(820)]
    save('batch.json',batch)
    assert json.loads(run('diff','batch.json','--out','big.json'))['新增']==820
    assert json.loads(run('sheet','big.json','--out','big.html'))['筛选行']==820
    assert '<img src=x>' not in (work/'big.html').read_text(encoding='utf-8')
    print('PASS: first run, 5 decisions, deduplication, 820-item review, holds and ID checks')
