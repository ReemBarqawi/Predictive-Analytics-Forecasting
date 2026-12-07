import json,sys
L=json.loads(open(sys.argv[1],encoding='utf-16-le').read())
s=[s for s in L['sections'] if s['displayName']=='Forecast'][0]
print('PAGE FILTERS:',s.get('filters'))
print('PAGE CONFIG:',s.get('config')[:800])
out=[]
for v in s['visualContainers']:
    c=json.loads(v['config'])
    sv=c.get('singleVisual',{}) or {}
    grp=c.get('singleVisualGroup')
    d=dict(name=c.get('name'),x=v['x'],y=v['y'],w=v['width'],h=v['height'],z=v.get('z'),
      type=sv.get('visualType') or ('GROUP' if grp else '?'),
      group=grp.get('displayName') if grp else None, parent=c.get('parentGroupName'),
      hidden=bool(c.get('layouts',[{}])[0].get('position',{}).get('...')) ,
      proj={k:[p['queryRef'] for p in vv] for k,vv in sv.get('projections',{}).items()},
      filters=v.get('filters'),
      title=None)
    vo=sv.get('vcObjects',{})
    try: d['title']=vo['title'][0]['properties']['text']['expr']['Literal']['Value']
    except: pass
    try: d['titleshow']=vo['title'][0]['properties']['show']['expr']['Literal']['Value']
    except: pass
    d['display']=c.get('layouts',[{}])[0].get('display')
    d['objects_keys']=list(sv.get('objects',{}).keys())
    d['query']=v.get('query')
    d['dataTransforms']=v.get('dataTransforms')
    out.append(d)
out.sort(key=lambda d:(d['y'],d['x']))
json.dump(out,open(sys.argv[2],'w',encoding='utf-8'),indent=1,ensure_ascii=False)
for d in out:
    print(f"{d['name'][:20]:20} {d['type'][:22]:22} x{d['x']:.0f} y{d['y']:.0f} w{d['w']:.0f} h{d['h']:.0f} z{d['z']} par={d['parent']} grp={d['group']} disp={d['display']} title={d['title']} {d['titleshow'] if 'titleshow' in d else ''}")
    for k,v in d['proj'].items(): print('     ',k,':',v)
    if d['filters'] and d['filters']!='[]': print('      FILTERS:',d['filters'][:600])
