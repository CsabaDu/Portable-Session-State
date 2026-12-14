import argparse, json, pathlib

def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))

def validate(d, old=None):
    if not (isinstance(d, dict) and d['schema_version'] == '1.0'):
        raise AssertionError('Unsupported schema')
    for k in ('state_id','scope','language','continuation_brief'):
        if not (isinstance(d[k], str) and d[k].strip()):
            raise AssertionError(k)
    if not (type(d['revision']) is int and d['revision'] > 0):
        raise AssertionError('Invalid state structure')
    for k in ('parents','gaps','changes'):
        if not (isinstance(d[k], list) and all((isinstance(x, str) for x in d[k]))):
            raise AssertionError(k)
    parents = d['parents']
    if d['state_id'] in parents or len(set(parents)) != len(parents) or any(not x.strip() for x in parents):
        raise AssertionError('Invalid parent IDs')
    for k in ('sources','records'):
        if not (isinstance(d[k], list)):
            raise AssertionError('Invalid state structure')
    s={x['id'] for x in d['sources']}; r={x['id'] for x in d['records']}
    if not (len(s) == len(d['sources']) and len(r) == len(d['records']) and (not s & r)):
        raise AssertionError('Duplicate IDs')
    for x in d['sources']:
        if not (all((isinstance(x[k], str) and x[k].strip() for k in ('id', 'locator', 'description')))):
            raise AssertionError('Invalid state structure')
    a = d['aliases']
    if not (isinstance(a, dict) and not set(a) & (r | s) and set(a.values()) <= r):
        raise AssertionError('Invalid aliases')
    kinds='evidence observation fact hypothesis finding decision assumption question task constraint artifact method'.split()
    for x in d['records']:
        if not (all((isinstance(x[k], str) and x[k].strip() for k in ('id', 'text', 'kind'))) and x['kind'] in kinds):
            raise AssertionError('Invalid state structure')
        for k, allowed in [('source_ids',s),('related_ids',r|set(a))]:
            if not (isinstance(x[k], list) and set(x[k]) <= allowed):
                raise AssertionError((x['id'], k))
        if not (x['kind'] != 'fact' or x['source_ids']):
            raise AssertionError('Fact lacks source')
    for x in d['records']:
        if 'supersedes' in x:
            if not (isinstance(x['supersedes'], list) and set(x['supersedes']) <= r | set(a) and (x['id'] not in x['supersedes'])):
                raise AssertionError('Invalid supersedes')
        if 'epistemic_status' in x:
            if not (x['epistemic_status'] in ('verified', 'reported', 'hypothesis', 'assumption', 'analytical', 'unknown')):
                raise AssertionError('Invalid state structure')
    if 'current_state' in d:
        if not (isinstance(d['current_state'], list)):
            raise AssertionError('Invalid state structure')
        keys=set()
        for x in d['current_state']:
            if not (isinstance(x['entity_key'], str) and x['entity_key'] and (x['entity_key'] not in keys)):
                raise AssertionError('Invalid state structure')
            keys.add(x['entity_key'])
            if not (x['status'] in ('supported', 'uncertain', 'conflict')):
                raise AssertionError('Invalid state structure')
            if not (isinstance(x['record_ids'], list) and x['record_ids'] and (set(x['record_ids']) <= r)):
                raise AssertionError('Invalid state structure')
            if not (isinstance(x['rationale'], str) and x['rationale'].strip()):
                raise AssertionError('Invalid state structure')
    if old is not None:
        validate(old)
        if not (old['state_id'] in d['parents'] and d['state_id'] != old['state_id'] and (d['revision'] > old['revision'])):
            raise AssertionError('Invalid state structure')
        if not ({x['id'] for x in old['records']} <= r | set(a)):
            raise AssertionError('Historical IDs missing')
        if not ({x['id'] for x in old['sources']} <= s):
            raise AssertionError('Historical sources missing')
        if not (set(old['aliases']) <= set(a)):
            raise AssertionError('Historical aliases missing')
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
