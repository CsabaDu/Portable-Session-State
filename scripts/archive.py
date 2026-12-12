import argparse, hashlib, json, pathlib, re, stat, tempfile, zipfile
from state import validate, render

LIMIT = 64 * 1024 * 1024
SAFE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,180}\Z')
def require(ok, message):
    if not ok: raise ValueError(message)
def digest(b): return hashlib.sha256(b).hexdigest()
def pair(files):
    names = set(files)
    js = [n for n in names if n.endswith('.json') and n != 'manifest.json']
    require(len(js)==1, 'Expected one state JSON')
    j = js[0]; m = j[:-5]+'.md'
    require(names == {j,m,'manifest.json'}, 'Unexpected or missing members')
    d = json.loads(files[j].decode('utf-8')); validate(d)
    require(files[m].decode('utf-8').replace('\r\n','\n') == render(d), 'Markdown differs from canonical state')
    manifest = json.loads(files['manifest.json'])
    version = manifest.get('skill_version') if isinstance(manifest, dict) else None
    require(version in ('1.1.0','1.2.0','1.3.0'), 'Manifest or SHA-256 mismatch')
    require(manifest == metadata(d,j,m,files,version), 'Manifest or SHA-256 mismatch')
    return d

def metadata(d,j,m,files,version="1.3.0"):
    return {'archive_version':'1.0','skill_version':version,'schema_version':d['schema_version'],'state_id':d['state_id'],'revision':d['revision'],'files':{n:{'sha256':digest(files[n]),'bytes':len(files[n])} for n in (j,m)}}

def inspect(path):
    with zipfile.ZipFile(path) as z:
        infos=z.infolist(); require(len(infos)==3,'Expected exactly three members')
        require(len({i.filename.casefold() for i in infos})==3,'Duplicate names')
        require(sum(i.file_size for i in infos)<=LIMIT,'Archive exceeds unpacked size limit')
        files={}
        for i in infos:
            require(SAFE.fullmatch(i.filename) and not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1,'Unsafe member')
            with z.open(i) as f: b=f.read(LIMIT+1)
            require(len(b)==i.file_size and len(b)<=LIMIT,'Invalid member size')
            files[i.filename]=b
    pair(files); return files

def pack(j,m,out):
    j,m,out=map(pathlib.Path,(j,m,out)); require(SAFE.fullmatch(j.name) and SAFE.fullmatch(m.name) and j.name!='manifest.json','Unsafe filename')
    require(j.stat().st_size+m.stat().st_size<=LIMIT,'Input exceeds size limit')
    files={j.name:j.read_bytes(),m.name:m.read_bytes()}; d=json.loads(files[j.name]); validate(d)
    files['manifest.json']=json.dumps(metadata(d,j.name,m.name,files),ensure_ascii=False,indent=2).encode()
    require(sum(map(len,files.values()))<=LIMIT,'Archive exceeds size limit'); pair(files)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        p=pathlib.Path(tmp)/'bundle.zip'
        with zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED) as z:
            for n,b in files.items(): z.writestr(n,b)
        require(inspect(p)==files,'Roundtrip mismatch')
        with out.open('xb') as f: f.write(p.read_bytes())

def unpack(path,out):
    files=inspect(path); out=pathlib.Path(out); out.mkdir(exist_ok=False)
    for n,b in files.items():
        with (out/n).open('xb') as f: f.write(b)

if __name__=='__main__':
    p=argparse.ArgumentParser(); s=p.add_subparsers(dest='mode',required=True)
    for mode,fields in [('pack',['json','md','output']),('unpack',['archive','output']),('verify',['archive'])]:
        a=s.add_parser(mode)
        for field in fields: a.add_argument(field)
    a=p.parse_args()
    if a.mode=='pack': pack(a.json,a.md,a.output)
    elif a.mode=='unpack': unpack(a.archive,a.output)
    else: inspect(a.archive)
    print('Archive checks passed')
