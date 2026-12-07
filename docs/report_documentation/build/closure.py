import json,sys,collections
S=sys.argv[1]
ld=lambda n: json.load(open(f'{S}/meta/{n}.json',encoding='utf-8-sig'))
deps=ld('deps'); meas=ld('measures'); tabs=ld('tables'); cols=ld('columns')
print(deps[0].keys()); print(meas[0].keys())
direct=set()
refs=json.load(open(S+'/refs.json'))
for v,lst in refs.items():
    for k,e,p,w in lst:
        if k=='Measure': direct.add(p)
print(len(direct))
# graph measure->(type,table,obj)
g=collections.defaultdict(set)
for d in deps:
    if d['OBJECT_TYPE']=='MEASURE':
        g[d['OBJECT']].add((d['REFERENCED_OBJECT_TYPE'],d['REFERENCED_TABLE'],d['REFERENCED_OBJECT']))
seen=set(); stack=list(direct); colsUsed=set(); tables=set(); other=set()
while stack:
    m=stack.pop()
    if m in seen: continue
    seen.add(m)
    for t,tb,o in g[m]:
        if t=='MEASURE': stack.append(o)
        elif t in('COLUMN','CALC_COLUMN'): colsUsed.add((tb,o,t)); tables.add(tb)
        elif t in ('TABLE','CALC_TABLE'): tables.add(tb or o)
        else: other.add((t,tb,o))
print('closure measures',len(seen)); print('tables',sorted(tables)); print('other',other)
print('cols',len(colsUsed))
json.dump(dict(direct=sorted(direct),closure=sorted(seen),cols=sorted(colsUsed),tables=sorted(tables)),open(S+'/closure.json','w'),indent=1)
