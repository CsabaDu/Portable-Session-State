import argparse, json, pathlib

def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))

def validate(d, old=None):
    assert isinstance(d, dict) and d['schema_version']=='1.0', 'Unsupported schema'
    for k in ('state_id','scope','language','continuation_brief'):
        assert isinstance(d[k],str) and d[k].strip(), k
    assert type(d['revision']) is int and d['revision']>0
    for k in ('parents','gaps','changes'):
        assert isinstance(d[k],list) and all(isinstance(x,str) for x in d[k]), k
    for k in ('sources','records'):
        assert isinstance(d[k],list)
    s={x['id'] for x in d['sources']}; r={x['id'] for x in d['records']}
    assert len(s)==len(d['sources']) and len(r)==len(d['records']) and not s&r, 'Duplicate IDs'
    for x in d['sources']:
        assert all(isinstance(x[k],str) and x[k].strip() for k in ('id','locator','description'))
    a=d['aliases']; assert isinstance(a,dict) and not set(a)&(r|s) and set(a.values())<=r
    kinds='evidence observation fact hypothesis finding decision assumption question task constraint artifact method'.split()
    for x in d['records']:
        assert all(isinstance(x[k],str) and x[k].strip() for k in ('id','text','kind')) and x['kind'] in kinds
        for k, allowed in [('source_ids',s),('related_ids',r|set(a))]:
            assert isinstance(x[k],list) and set(x[k])<=allowed, (x['id'],k)
        assert x['kind']!='fact' or x['source_ids'], 'Fact lacks source'
    for x in d['records']:
        if 'supersedes' in x:
            assert isinstance(x['supersedes'],list) and set(x['supersedes']) <= (r|set(a)) and x['id'] not in x['supersedes'], 'Invalid supersedes'
        if 'epistemic_status' in x:
            assert x['epistemic_status'] in ('verified','reported','hypothesis','assumption','analytical','unknown')
    if 'current_state' in d:
        assert isinstance(d['current_state'],list)
        keys=set()
        for x in d['current_state']:
            assert isinstance(x['entity_key'],str) and x['entity_key'] and x['entity_key'] not in keys
            keys.add(x['entity_key'])
            assert x['status'] in ('supported','uncertain','conflict')
            assert isinstance(x['record_ids'],list) and x['record_ids'] and set(x['record_ids']) <= r
            assert isinstance(x['rationale'],str) and x['rationale'].strip()
    if old:
        validate(old)
        assert old['state_id'] in d['parents'] and d['state_id']!=old['state_id'] and d['revision']>old['revision']
        assert {x['id'] for x in old['records']}<=r|set(a), 'Historical IDs missing'
        assert {x['id'] for x in old['sources']}<=s, 'Historical sources missing'
        assert set(old['aliases'])<=set(a), 'Historical aliases missing'
    return len(s),len(r)

def render(d):
    validate(d)
    lines=['# Portable Session State','']
    for k,v in d.items():
        lines.extend(['## '+k,''])
        if isinstance(v,str): lines.append(v)
        elif isinstance(v,list):
            for item in v:
                if isinstance(item,dict):
                    lines.append('### '+str(item.get('id','Record')))
                    for key,val in item.items(): lines.append('- **'+key+'**: '+(val if isinstance(val,str) else json.dumps(val,ensure_ascii=False)))
                else: lines.append('- '+str(item))
        else: lines.append(json.dumps(v,ensure_ascii=False,indent=2))
        lines.append('')
    return '\n'.join(lines)+'\n'

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['validate','render']); p.add_argument('input'); p.add_argument('output',nargs='?'); p.add_argument('--previous',action='append',default=[]); args=p.parse_args()
    d=load(args.input); print('Validated sources, records:',validate(d))
    for previous in args.previous: validate(d,load(previous))
    if args.mode=='render':
        with pathlib.Path(args.output).open('x',encoding='utf-8') as f: f.write(render(d))
