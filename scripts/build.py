"""Construct the offline browser library. No workbooks, credentials or raw API responses in public."""
from sources import *
import hashlib, zipfile
from waves import attach
ROOT=BASE/'public'
PRIVATE=BASE/'.local'
def norm(s):return ' '.join(s.strip().split()).casefold()
def selected(area,seen):
    names={norm(b['name']) for b in seen if b.get('name')}
    latin={norm(b['sci']) for b in seen if b.get('sci')}
    found=set()
    for b in ordered(area):
        sci=norm(b['sci'])
        if sci in found or sci in latin or norm(b['name']) in names:continue
        found.add(sci)
        yield b
def state():
    p=PRIVATE/'courses.json'
    if not p.exists():
        areas=[{'id':'hn','name':'海南','rows':birds()}] if (BASE/'data/hainan.json').is_file() else []
        return {'areas':areas,'seen':[]}
    return json.loads(p.read_text())
def generated_notes():
    path=PRIVATE/'id-notes.json'
    return json.loads(path.read_bytes()) if path.exists() else {}
def builtin_notes():
    notes={}
    for f in (BASE/'data').glob('notes*.json'): notes.update(json.loads(f.read_bytes()))
    return notes
def catalog():
    st=state()
    seed_path=BASE/'data/hn-media.json'
    seed=json.loads(seed_path.read_text()) if seed_path.exists() else {}
    notes=builtin_notes()
    generated=generated_notes()
    details={}
    courses=[]
    for area in st['areas']:
        course={'id':area['id'],'name':area['name'],'birds':[]}
        for b in selected(area['rows'],[] if area.get('filtered') else st['seen']):
            sci=b['sci']
            course['birds'].append(b)
            if sci in details:continue
            d=details[sci]={'notes':notes.get(sci,generated.get(sci,[]))}
            if sci in generated and sci not in notes:d['generated']=True
            for service,kind in [('in','photos'),('xc','sounds')]:
                path=CACHE/('selection-'+service+'-'+slug(sci)+'.json')
                items=json.loads(path.read_text()) if path.exists() else seed.get(sci,{}).get(kind,[])
                d[kind]=[dict(item,bytes=(ROOT/item['file']).stat().st_size) for item in items if (ROOT/item['file']).is_file()]
            if sci=='Coracina macei': d['taxon']='Coracina javensis'
            if sci=='Pterorhinus chinensis':d['photos'].sort(key=lambda p:'海南' not in p['loc'] and 'Hainan' not in p['loc'])
        courses.append(course)
    return {'courses':courses,'details':details}
def build():
    data=catalog()
    attach(data,ROOT,PRIVATE)
    payload=json.dumps(data,ensure_ascii=False,separators=(',',':'))
    version=hashlib.sha256(payload.encode()).hexdigest()[:12]
    p=ROOT/'library.js'
    tmp=p.with_suffix('.new')
    tmp.write_text('window.LIBRARY='+payload+';\nwindow.datasetVersion="'+version+'";\n')
    tmp.replace(p)
    return data
def assets(data):
    for d in data['details'].values():
        for item in d['photos']+d['sounds']:yield item['file']
def package(data=None):
    data=data or build()
    out=BASE/'dist'
    out.mkdir(exist_ok=True)
    bundle=out/'羽习-离线版.zip'
    temp=bundle.with_suffix('.tmp')
    with zipfile.ZipFile(temp,'w') as z:
        for p in sorted(ROOT.iterdir()):
            if p.is_file() and not p.name.startswith('.'): z.write(p,p.name)
        for file in sorted(set(assets(data))): z.write(ROOT/file,file)
    temp.replace(bundle)
    print(bundle)
if __name__=='__main__':
    data=build()
    for c in data['courses']:print(c['name'],len(c['birds']))
    for field in ['photos','sounds','notes']:
        sizes=[len(d[field]) for d in data['details'].values()]
        print(field,sum(sizes),sum(n>0 for n in sizes))
    if '--zip' in sys.argv:package(data)
