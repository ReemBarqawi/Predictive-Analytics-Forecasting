import json,sys,re
S=sys.argv[1]
L=json.loads(open(S+'/pbix/Report/Layout',encoding='utf-16-le').read())
s=[s for s in L['sections'] if s['displayName']=='Forecast'][0]
def walk(o,acc,path=''):
    if isinstance(o,dict):
        for kind in ('Measure','Column','Aggregation','HierarchyLevel'):
            if kind in o and isinstance(o[kind],dict) and 'Property' in o[kind]:
                ex=o[kind].get('Expression',{}).get('SourceRef',{})
                acc.add((kind,ex.get('Entity') or ex.get('Source'),o[kind]['Property'],path.split('/')[1] if path.count('/')>1 else path))
        for k,v in o.items(): walk(v,acc,path+'/'+k)
    elif isinstance(o,list):
        for v in o: walk(v,acc,path)
res={}
for v in s['visualContainers']:
    c=json.loads(v['config']); acc=set()
    # resolve source aliases
    walk(c,acc); walk(json.loads(v.get('filters','[]') or '[]'),acc,'/filters/x')
    sv=c.get('singleVisual',{})
    alias={}
    for f in (sv.get('prototypeQuery',{}) or {}).get('From',[]): alias[f['Name']]=f['Entity']
    out=sorted({(k,alias.get(e,e),p,where) for k,e,p,where in acc})
    res[c['name']]=out
    # action button links / bookmarks
    vo=sv.get('vcObjects',{}); ob=sv.get('objects',{})
    extra={}
    for key in ('visualLink',):
        if key in vo: extra[key]=vo[key]
    txt=[]
    for key in ('text','general'):
        pass
    print('==',c['name'],sv.get('visualType'),'| link:',json.dumps(vo.get('visualLink',''))[:400])
    for r in out: print('   ',r)
json.dump(res,open(S+'/refs.json','w'),indent=1)
print('BOOKMARKS:')
cfg=json.loads(L['config'])
for b in cfg.get('bookmarks',[]):
    print(' ',b.get('displayName'),b.get('name'),[c.get('displayName') for c in b.get('children',[])])
