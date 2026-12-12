"""Read-only exact comparison of validated canonical states."""
import argparse
import json
from state import load, validate


def diff(a, b):
    only_a = sorted(a.keys() - b.keys())
    only_b = sorted(b.keys() - a.keys())
    common = a.keys() & b.keys()
    modified = {k: sorted(f for f in a[k].keys() | b[k].keys()
                          if f not in a[k] or f not in b[k] or a[k][f] != b[k][f])
                for k in sorted(common) if a[k] != b[k]}
    unchanged = sorted(common - modified.keys())
    return dict(count_a=len(a), count_b=len(b), only_a=only_a, only_b=only_b,
                unchanged=unchanged, modified=modified)


def compare(a, b):
    validate(a)
    validate(b)
    out = {}
    for field, key in [('records', 'id'), ('sources', 'id'), ('current_state', 'entity_key')]:
        out[field] = diff({x[key]: x for x in a.get(field, [])},
                          {x[key]: x for x in b.get(field, [])})
    out['aliases'] = diff({k: {'target': v} for k, v in a['aliases'].items()},
                          {k: {'target': v} for k, v in b['aliases'].items()})
    out['metadata_changed'] = sorted(k for k in a.keys() | b.keys()
        if k not in ('records', 'sources', 'current_state', 'aliases')
        and (k not in a or k not in b or a[k] != b[k]))
    out['state_a'] = a['state_id']
    out['state_b'] = b['state_id']
    out['a_is_direct_parent_of_b'] = a['state_id'] in b['parents']
    out['b_is_direct_parent_of_a'] = b['state_id'] in a['parents']
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('a'); p.add_argument('b'); args = p.parse_args()
    print(json.dumps(compare(load(args.a), load(args.b)), ensure_ascii=False, indent=2))
