import json,sys,tempfile,subprocess,itertools,random,hashlib
from pathlib import Path
script=Path(sys.argv[1]).resolve(); n=0;counts={}; digest=hashlib.sha256(); rng=random.Random(92187)
def record(t):
 return dict(zip(('left_factor','left_level','right_factor','right_level'),t))
def canonical(r):
 a=(r['left_factor'],r['left_level']);b=(r['right_factor'],r['right_level']);return tuple((*min(a,b),*max(a,b)))
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'data.json'
 for i in range(40):
  names=['aa','b','f3','z','v'][:2+i%4]; levels={k:[f'{k}{j}' for j in range(2+(i+j)%3)] for j,k in enumerate(names)}
  universe=set((a,x,b,y) for a,b in itertools.combinations(sorted(names),2) for x in levels[a] for y in levels[b]); universe=sorted(universe)
  for mode in range(6):
   nr=3+i%9 if mode!=4 else 0
   rows=[{'id':f'r{j:03d}','levels':{k:rng.choice(v) for k,v in levels.items()}} for j in range(nr)]
   evid={}
   for r in rows:
    for a,b in itertools.combinations(sorted(names),2): evid.setdefault((a,r['levels'][a],b,r['levels'][b]),[]).append(r['id'])
   seen=set(evid);unseen=set(universe)-seen
   if mode in (0,1,2): req=set(sorted(seen)[:max(1,len(seen)//3)]);forbid=set(sorted(unseen)[:2]);
   elif mode==3: req={next(iter(sorted(unseen)))} if unseen else set(sorted(seen)[:1]);forbid=set(sorted(seen)[:1])-req
   else: req=set(sorted(universe)[:2]);forbid=set(sorted(universe)[2:4])
   covered=req&seen;missing=req-seen;bad=forbid&seen
   if not req and not forbid: forbid={universe[0]}
   claims={'covered_required_pairs':[record(x) for x in sorted(covered)],'missing_required_pairs':[record(x) for x in sorted(missing)],'observed_forbidden_pairs':[record(x) for x in sorted(bad)]}
   if mode==1: claims.pop('missing_required_pairs')
   if mode==2: claims['covered_required_pairs']=[]
   if mode==5: claims['observed_forbidden_pairs']=[record(universe[-1])]
   inp={'schema_version':1,'factors':levels,'required_pairs':[record(x) for x in sorted(req)],'forbidden_pairs':[record(x) for x in sorted(forbid)],'observed_rows':rows,'claims':claims}
   expected='FAIL' if missing or bad or mode in(2,5) else ('REVIEW' if mode==1 else 'PASS')
   p.write_text(json.dumps(inp)); results=[subprocess.run([sys.executable,str(script),str(p)],capture_output=True,text=True) for _ in range(2)]
   assert results[0].stdout==results[1].stdout and results[0].returncode==results[1].returncode, (i,mode,'repeat')
   result=json.loads(results[0].stdout)
   assert result['status']==expected,(i,mode,result)
   for field,items in [('covered_required_pairs',covered),('missing_required_pairs',missing),('observed_forbidden_pairs',bad)]:assert [canonical(x) for x in result[field]]==sorted(items),(i,mode,field,result)
   assert result['observed_row_count']==len(rows)
   assert result['distinct_observed_pair_count']==len(seen)
   assert result['unclassified_observed_pair_count']==len(seen-(req|forbid))
   assert [(canonical(x['pair']),x['row_ids']) for x in result['forbidden_evidence']]==[(x,evid[x]) for x in sorted(bad)]
   assert result['missing_claims']==(['missing_required_pairs'] if mode==1 else []),(mode,result)
   expect_contradictions=[]
   for field,items in [('covered_required_pairs',covered),('missing_required_pairs',missing),('observed_forbidden_pairs',bad)]:
    if field in claims and {canonical(x) for x in claims[field]}!=items:
     expect_contradictions.append({'field':field,'claimed':[record(x) for x in sorted(canonical(k) for k in claims[field])],'observed':[record(x) for x in sorted(items)]})
   assert result['contradictions']==expect_contradictions,(mode,result)
   assert result['schema_version']==1
   assert results[0].returncode=={'PASS':0,'FAIL':1,'REVIEW':2}[expected]
   counts[expected]=counts.get(expected,0)+1;n+=1;digest.update(results[0].stdout.encode())
print(json.dumps({'cases':n,'repeat_runs':n,'status_counts':counts,'sha256_concat_stdout':digest.hexdigest(),'oracle':'independent pair-set enumeration on supplied rows, complete exact pair sets and witness row IDs'},sort_keys=True,indent=2))
