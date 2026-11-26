"""E5 confound check: is the cost defect stable across input permutations (E8 present at both revisions)?"""
import duckdb, collections, sys, json
W=sys.argv[1]; S='dbt_synthea_dev'
def rows(p):
    con=duckdb.connect(p,read_only=True); df=con.execute(f'select * from {S}.cost').df(); con.close()
    k=[c for c in df.columns if not (c.endswith('_id') and not c.endswith('concept_id') and c!='person_id')]
    return collections.Counter(map(tuple,df[k].astype(str).values))
pairs=[(f'{W}/db/ep_ae79114/buggy.duckdb',f'{W}/db/ep_ae79114/fixed.duckdb')]+[(f'{W}/db/e5pair/bug_s{s}.duckdb',f'{W}/db/e5pair/fix_s{s}.duckdb') for s in range(1,6)]
per=[]; sets=[]
for b,f in pairs:
    B,F=rows(b),rows(f); d=B-F; per.append(sum(d.values())); sets.append(set(d))
stable=set.intersection(*sets)
out={'defective_cost_rows_per_permutation':per,'distinct_defective_contents_in_all_6':len(stable),
     'distinct_defective_contents_in_any':len(set.union(*sets))}
print(json.dumps(out))
