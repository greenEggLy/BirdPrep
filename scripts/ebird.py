"""Convert a full-year eBird bar chart to a private, importable study list."""
import argparse
from collections import defaultdict
from datetime import datetime
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

from build import BASE, PRIVATE, norm, selected, state
from sources import RUNTIME

DEPS = Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'
TAX_URL = 'https://api.ebird.org/v2/ref/taxonomy/ebird?fmt=json&locale=zh_SIM'
TAX_FILE = PRIVATE/'ebird/taxonomy-zh_SIM.json'
CATEGORIES = {'spuh':'未定种', 'slash':'多个可能种', 'domestic':'家养型', 'issf':'亚种或亚种组',
              'hybrid':'杂交', 'form':'其他类型', 'intergrade':'过渡型'}
# Specific name changes, not a general rule for matching a species epithet.
FORMER = {'Botaurus sinensis':'Ixobrychus sinensis',
          'Poliolimnas cinereus':'Amaurornis cinerea'}

def taxonomy(refresh=False, *, allow_packaged=True):
    index = BASE/'data'/'names.json'
    if allow_packaged and not refresh and not TAX_FILE.exists() and index.exists():
        return json.loads(index.read_text(encoding='utf-8'))
    if refresh or not TAX_FILE.exists():
        raw = subprocess.check_output(['curl','-q','--compressed','-fsSL','--max-time','50','--retry','1',TAX_URL],stderr=subprocess.DEVNULL,**RUNTIME)
        taxa = json.loads(raw)
        if not any(t.get('comName')=='海南山鹧鸪' for t in taxa):
            raise ValueError('eBird 名录下载异常，未更新本地缓存。')
        TAX_FILE.parent.mkdir(parents=True,exist_ok=True)
        tmp=TAX_FILE.with_suffix('.tmp')
        tmp.write_bytes(raw)
        tmp.replace(TAX_FILE)
    return json.loads(TAX_FILE.read_text())

def parse_chart(path):
    lines=path.read_text(encoding='utf-8-sig').splitlines()
    pos=[i for i,line in enumerate(lines) if line.startswith('Sample Size:\t')]
    if len(pos)!=1:
        raise ValueError('请使用未修改的 eBird「下载直方图数据」全年 txt 文件。')
    idx=pos[0]
    def values(row):
        cells=row.split('\t')
        if len(cells)<49 or any(c.strip() for c in cells[49:]):
            raise ValueError('需要 1 至 12 月共 48 段，请重新下载全年表。')
        return [float(v) for v in cells[1:49]]
    labels=next((x.split('\t')[1:49:4] for x in reversed(lines[:idx]) if x.count('\t')>=48),[])
    if labels!='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split():
        raise ValueError('月份顺序与全年原表不符，请保留英文月份表头。')
    weights=values(lines[idx])
    if any(not v.is_integer() or v<0 for v in weights):
        raise ValueError('样本量必须是非负整数。')
    data=[]
    for line in lines[idx+1:]:
        if not line.strip(): continue
        name=line.split('\t')[0].strip()
        vals=values(line)
        if not name or any(not 0<=v<=1 for v in vals):
            raise ValueError(f'请检查原表中的名称和频率，出错行 {name[:30]}。')
        data.append([name,*vals])
    n=re.search(r'Number of taxa:\s*(\d+)','\n'.join(lines[:idx]))
    if not data or (n and len(data)!=int(n[1])):
        raise ValueError('原表的鸟种行数与表头不符。')
    return list(map(int,weights)),data

def month_rate(row,weights,m):
    start=4*(m-1)
    w=weights[start:start+4]
    if not sum(w): return None
    return 100*sum(x*y for x,y in zip(row[start+1:start+5],w))/sum(w)

def report(path,area,months,taxa,st):
    weights,data=parse_chart(path)
    sizes=[sum(weights[i:i+4]) for i in range(0,48,4)]
    if not any(sizes[m-1] for m in months): raise ValueError('所选月份均无清单，请改选月份。')
    lookup=defaultdict(list)
    for t in taxa:
        for key in {t['comName'],t['sciName']}:
            lookup[norm(key)].append(t)
    seen=st['seen']
    old=next((a['rows'] for a in st['areas'] if a['name']==area),[])
    prior=list(selected(old,seen))
    scis={norm(x['sci']) for x in seen if x.get('sci')}
    names={norm(x['name']) for x in seen}
    by_sci={b['sci']:b for b in old}
    by_name={b['name']:b for b in old}
    def matches(raw):
        # eBird may wrap the scientific name in an HTML emphasis tag.
        sci=re.search(r'<em[^>]*class=["\']sci["\'][^>]*>([^<]+)</em>',raw)
        return lookup.get(norm(sci[1] if sci else raw),[])
    current={t['sciName'] for row in data for t in matches(row[0]) if t['category']=='species'}
    found=set()
    removed=[]
    included=[]
    valid=0
    for i,row in enumerate(data):
        raw=row[0]
        candidates=matches(raw)
        if len(candidates)!=1:
            removed.append([raw,'名称待核对','未唯一匹配简体中文名或学名',i])
            continue
        t=candidates[0]
        if t['category']!='species':
            removed.append([raw,CATEGORIES.get(t['category'],'非种级'),t['sciName'],i])
            continue
        valid+=1
        cn,latin=t['comName'],t['sciName']
        if latin in found: raise ValueError(f'原表中有重复物种 {cn}，请检查。')
        found.add(latin)
        rates=[month_rate(row,weights,m) for m in months]
        live=[v for v in rates if v is not None]
        if not any(live):
            removed.append([raw,'所选月份无正频率',latin,i])
            continue
        if latin=='Enicurus sinensis' and 'enicurus leschenaulti' in scis and norm(latin) not in scis and norm(cn) not in names:
            removed.append([raw,'拆分待核对','旧表有白额燕尾，需核对原观察地点',i])
            continue
        # Keep the import identity of the same destination for existing media.
        previous=by_sci.get(latin) or by_sci.get(FORMER.get(latin)) or by_name.get(cn)
        if previous and previous['name']==cn and previous['sci']!=latin and previous['sci'] in current:
            previous=None
        name=previous['name'] if previous else cn
        ident=previous['sci'] if previous else latin
        if norm(FORMER.get(latin,'')) in scis: ident=FORMER[latin]
        if norm(latin) in scis: ident=latin
        if norm(cn) in names: name=cn
        if norm(ident) in scis: why='已见学名匹配'
        elif norm(name) in names: why='已见中文名匹配'
        else: why='未匹配到已见记录'
        if why.startswith('未') and all(row[j+1] in (0,.0015) for m in months for j in range(4*m-4,4*m)):
            why='仅有极低频值，谨慎参考'
        included.append(dict(name=name,sci=ident,rate=sum(live)/len(live),rates=rates,
            order=(previous or {}).get('order') or t['order'],family=(previous or {}).get('family') or t['familySciName'],
            raw=cn,latin=latin,code=t['speciesCode'],idx=i,why=why))
    if not valid: raise ValueError('没有识别出鸟种，请在 eBird 中选择简体中文名或学名后重新下载。')
    if not included: raise ValueError('这些月份没有可导入的鸟种，请检查表格或改选月份。')
    if len({norm(b['sci']) for b in included})!=len(included):
        raise ValueError('旧名映射后出现重复物种，请换用新目的地名称核对。')
    targets=list(selected(included,seen))
    rank={b['sci']:i+1 for i,b in enumerate(targets)}
    included.sort(key=lambda b:(b['sci'] not in rank,-b['rate']))
    for b in included:b['rank']=rank.get(b['sci'])
    before={b['sci'] for b in prior}
    comparison=[]
    for b in prior:
        comparison.append([b['name'],b['sci'],b.get('jan'),b.get('dec'),b.get('count'),
            '仍在预习表' if b['sci'] in rank else '仅旧课收录',rank.get(b['sci'])])
    for b in targets:
        if before and b['sci'] not in before:
            comparison.append([b['name'],b['sci'],None,None,None,'本次新增',b['rank']])
    return dict(area=area,filename=path.name,months=months,weights=weights,sizes=sizes,raw=data,
        included=included,removed=removed,comparison=comparison,valid=valid,seen=len(seen),
        targetCount=len(rank),taxonomy=TAX_URL)

def verify(file,r,seen):
    from manage import read_book
    rows=read_book(file.read_bytes(),True)
    actual=list(selected(rows,seen))
    expected=[x for x in r['included'] if x['rank']]
    if len(rows)!=len(r['included']) or len(actual)!=len(expected):
        raise ValueError('回读清单数量不一致，请检查工作簿。')
    for a,b in zip(rows,r['included']):
        if (a['name'],a['sci'])!=(b['name'],b['sci']) or not math.isclose(a['rate'],b['rate'],abs_tol=1e-9):
            raise ValueError('月频率校验失败，涉及 '+b['name'])
    if [b['sci'] for b in actual]!=[b['sci'] for b in expected]:
        raise ValueError('预习顺序校验失败。')
    return actual

def export(r,folder,seen):
    folder.mkdir(parents=True,exist_ok=True)
    label='全年' if len(r['months'])==12 else '和'.join(f'{m}月' for m in r['months'])
    dest=folder/(r['area']+'-'+label+'预习.xlsx')
    if dest.exists(): raise ValueError('同名文件已存在，请换一个输出目录。')
    with tempfile.TemporaryDirectory(dir=folder) as td:
        work=Path(td)
        (work/'node_modules').symlink_to(DEPS/'node/node_modules',target_is_directory=True)
        (work/'workbook.mjs').write_bytes((BASE/'scripts/ebird_workbook.mjs').read_bytes())
        (work/'report.json').write_text(json.dumps(r,ensure_ascii=False))
        job=subprocess.run([DEPS/'node/bin/node','workbook.mjs'],cwd=work,capture_output=True,text=True)
        if job.returncode:
            raise ValueError('Excel 生成失败。'+(job.stderr or job.stdout)[-650:])
        from ebird_format import finish
        book=work/'report.xlsx'
        finish(book,r)
        preview=verify(book,r,seen)
        book.rename(dest)
    print(f'原表 {len(r["raw"])} 行，种级 {r["valid"]} 种。所选月份已见 {len(r["included"])-len(preview)} 种，待预习 {len(preview)} 种。')
    reviews=sum('核对' in row[1] for row in r['removed'])
    if reviews: print(f'另有 {reviews} 条待核对，详见「未纳入」。')
    for i,t in enumerate(preview[:10],1): print(f'{i:2}. {t["name"]}  {t["rate"]:.2f}%')
    print(dest)
    return dest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('chart',nargs='?',type=Path)
    p.add_argument('--area')
    p.add_argument('--months')
    p.add_argument('--seen',type=Path)
    p.add_argument('--output',type=Path)
    p.add_argument('--refresh',action='store_true')
    p.add_argument('--reveal',action='store_true')
    args=p.parse_args()
    if not args.chart:
        paths=shlex.split(input('请把 eBird 全年 txt 原表拖到这里，按回车：'))
        if len(paths)!=1: raise ValueError('一次只处理一份原表。')
        args.chart=Path(paths[0])
    area=(args.area or input('地区名称（同名时沿用旧课鸟名，不覆盖课程）：')).strip()
    if not 1<=len(area)<=22 or re.search(r'[/\\:\x00-\x1f]',area) or area[0] in '.=-+@':
        raise ValueError('请使用 1 至 22 字的目的地名称。')
    months=args.months or input('月份（例如 12,1 或 4,5,6）：')
    ms=sorted(set(int(m) for m in re.split('[,，、 ]+',months.strip()) if m))
    if not ms or not all(1<=m<=12 for m in ms):raise ValueError('月份需要在 1–12 之间。')
    st=state()
    from manage import read_book
    if args.seen: st['seen']=read_book(args.seen.read_bytes(),False)
    result=report(args.chart,area,ms,taxonomy(args.refresh),st)
    print('清单数：'+'，'.join(f'{m} 月 {result["sizes"][m-1]} 份' for m in ms))
    print('正在生成 Excel，个人清单只在本机处理。',flush=True)
    dest=export(result,args.output or BASE/'outputs'/datetime.now().strftime('%Y%m%d-%H%M%S'),st['seen'])
    if args.reveal:
        subprocess.run(['open','-R',dest],check=False)

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,subprocess.CalledProcessError) as err:raise SystemExit('未能生成清单：'+str(err))
