import json,sys,collections
S=sys.argv[1]
ld=lambda n: json.load(open(f'{S}/meta/{n}.json',encoding='utf-8-sig'))
tabs={t['ID']:t for t in ld('tables')}; cols=ld('columns'); meas=ld('measures'); deps=ld('deps')
cl=json.load(open(S+'/closure.json'))
M={m['Name']:m for m in meas}
out={'measures':{}}
nodesc=0
for n in cl['closure']:
    m=M[n]; 
    if not m.get('Description'): nodesc+=1
    out['measures'][n]=dict(table=tabs[m['TableID']]['Name'],expr=m['Expression'],desc=m.get('Description'),fmt=m.get('FormatString'),folder=m.get('DisplayFolder'),hidden=m.get('IsHidden'),err=m.get('ErrorMessage'),
      refs=sorted({(d['REFERENCED_OBJECT_TYPE'],d['REFERENCED_TABLE'],d['REFERENCED_OBJECT']) for d in deps if d['OBJECT_TYPE']=='MEASURE' and d['OBJECT']==n}))
print('measures without description',nodesc,'of',len(cl['closure']))
print('tables of measures',collections.Counter(v['table'] for v in out['measures'].values()))
print('errors',[k for k,v in out['measures'].items() if v['err']])
want=set(cl['tables'])|{'dim_zone_summary','dim_product','dim_business_class','dim_metric','fact_model_performance','Chart View'}
C={}
for c in cols:
    t=tabs[c['TableID']]['Name']
    if t in want and c.get('Type')!=3:
        C.setdefault(t,[]).append(dict(name=c.get('ExplicitName') or c.get('InferredName'),type=c.get('ExplicitDataType'),kind=c.get('Type'),expr=c.get('Expression'),desc=c.get('Description'),src=c.get('SourceColumn'),hidden=c.get('IsHidden')))
print(cols[0].keys())
out['columns']=C
nd=sum(1 for t in C.values() for c in t if c['desc']); print('cols with desc',nd)
P={}
for p in ld('parts'):
    t=tabs[p['TableID']]['Name']
    if t in want: P[t]=dict(type=p['Type'],mode=p['Mode'],q=p.get('QueryDefinition'),refreshed=p.get('RefreshedTime'))
out['parts']=P; out['exprs']={e['Name']:e['Expression'] for e in ld('exprs')}
out['tables']={t['Name']:dict(desc=t.get('Description'),hidden=t.get('IsHidden'),calc=None) for t in tabs.values() if t['Name'] in want}
print(ld('parts')[0].keys())
json.dump(out,open(S+'/data.json','w',encoding='utf-8'),indent=1,ensure_ascii=False,default=str)
