"""Independent re-derivation of headline numbers (pandas multisets; shares no code with checks.py)."""
import duckdb, sys, collections, json, glob, os, re
W=sys.argv[1]; DB=f'{W}/db'; S='dbt_synthea_dev'
def rows(path, t):
    con=duckdb.connect(path, read_only=True)
    df=con.execute(f'select * from {S}."{t}"').df(); con.close()
    keep=[c for c in df.columns if not (c.endswith('_id') and not c.endswith('concept_id') and c!='person_id')]
    return df[keep].astype(str)
def msdiff(a,b):  # multiset a-b on common columns
    cols=[c for c in a.columns if c in b.columns]
    ca=collections.Counter(map(tuple,a[cols].values)); cb=collections.Counter(map(tuple,b[cols].values))
    return sum((ca-cb).values()), sum(v for k,v in ca.items() if k not in cb)
out={}
for c,tabs in {'89188d1':['measurement'],'ae79114':['cost'],'4b958b2':['drug_exposure'],
               'd2a21bc':['condition_occurrence','cost','drug_exposure','observation','visit_detail','condition_era','drug_era']}.items():
    m=v=0
    for t in tabs:
        a,b=rows(f'{DB}/ep_{c}/buggy.duckdb',t),rows(f'{DB}/ep_{c}/fixed.duckdb',t); x,y=msdiff(a,b); m+=x; v+=y
    out[c]={'defective':m,'per_row_visible':v}
for rev in ['9b27fa1_p','9b27fa1','33fdbfa','236f52a_p','c2bf3ea']:
    d=f'{DB}/sh_{rev}'; seeds=sorted(int(os.path.basename(p)[1:-7]) for p in glob.glob(f'{d}/s*.duckdb') if not p.endswith('.wal'))
    base={t:rows(f'{d}/s0.duckdb',t) for t in ['cost','visit_occurrence','visit_detail']}
    ch=0
    for s in seeds[1:]:
        if any(sum(msdiff(base[t],rows(f'{d}/s{s}.duckdb',t)))>0 or sum(msdiff(rows(f'{d}/s{s}.duckdb',t),base[t]))>0 for t in base): ch+=1
    out['shuffle_'+rev]=f'{ch}/{len(seeds)-1}'
tests={}
for d in glob.glob(f'{DB}/ep_*'):
    f=lambda k: set(re.findall(r'(?:Failure|Error) in test (\S+)', re.sub(r'\x1b\[[0-9;]*m','',open(f'{d}/t_{k}.duckdb.test.log').read())))
    tests[d.split('ep_')[1]]=len(f('a_buggy')-f('a_fixed'))
out['tests_at_buggy_commit_detecting']=tests
print(json.dumps(out,indent=1))
