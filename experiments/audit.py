"""Ledger content audit for the July (5831cfc) and October (d1b79ec) runs, reported separately."""
import re, json, subprocess, collections, pandas as pd, numpy as np, sys
from paths import PIPELINE_REPO as REPO, WORK_DIR
D = str(WORK_DIR) + "/"
def git(*a): return subprocess.run(["git","-C",REPO,*a],capture_output=True,text=True).stdout

def cat(step, metric):
    if step in ('B.1','B.3','MISS.1') or metric in ('dd_rows','dd_nonnegative','dd_finite','edd_consistency','era2014_encoded'): return 'Structural integrity'
    if metric.startswith('handcheck') or metric.startswith('faostat_corr') or step=='H.3': return 'Numerical agreement or reproduction'
    if metric.startswith('vardecomp'): return 'Mathematical identity'
    if step in ('SCOPE.2','SCOPE.3') or metric.startswith('era2014_jump'): return 'Data-quality or scoping criterion'
    if metric.endswith('_built') or step=='G.2' or metric in ('corpus_coded','manifest_complete'): return 'Artifact completeness'
    if metric in ('no_zeroloss_pilot','no_zeroloss_nominated'): return 'Decision guardrail'
    if step in ('H.1','H.2','R1','R2','T5','H.4'): return 'Process or evidence hygiene'
    if step in ('C.1','C.thr.3','D.2','E.3','F.1','F.3','A.5','MD.4','MD.6'): return 'Expected-result assertion'
    return 'UNCODED'

CRIT = re.compile(r'(>=|<=|==|(?<![a-z])[<>]|≈|~0|\bshould\b|\bexpected\b|\bstable\b|ideal)', re.I)
NONCRIT = re.compile(r'(informational|context|data-estimated|uncorrected|intermediate|superseded)', re.I)

def asserts(rev):
    files = [f for f in git("ls-tree","-r","--name-only",rev).split() if re.match(r'study_long/(scripts|src)/[^/]+\.py$', f)]
    out=[]
    for f in files:
        s=git("show",f"{rev}:{f}")
        n=len(re.findall(r'^\s*assert\b', s, re.M))
        if n: out.append(dict(file=f.replace('study_long/',''), plain_asserts=n, writes_ledger=bool(re.search(r'ledger\.(check|note|record)\(', s))))
    return pd.DataFrame(out)

res={}
for name,f,rev in (("July",D+"ledger_jul.csv","5831cfc"),("October",D+"ledger_oct.csv","d1b79ec")):
    d=pd.read_csv(f, dtype=str, keep_default_na=False)
    r={}
    r['rows']=len(d); r['step_ids']=d.step.nunique(); r['status']=d.status.value_counts().to_dict()
    per=d.groupby('step').size(); r['steps_multi_row']=int((per>1).sum()); r['max_rows_per_step']=int(per.max())
    p=d[d.status=='PASS']; pp=p.groupby('step').size()
    r['steps_with_pass']=len(pp); r['pass_steps_multi_check']=int((pp>1).sum())
    r['pass_checks_sharing_step']=int(pp[pp>1].sum())
    r['pass_checks_sole_in_step']=int(pp[pp==1].sum())
    p=p.assign(category=[cat(a,b) for a,b in zip(p.step,p.metric)])
    r['pass_by_category']=p.category.value_counts().to_dict()
    n=d[d.status=='NOTE'].copy()
    n['latent']=[bool(CRIT.search(e)) and not NONCRIT.search(e) for e in n.expected]
    r['note_latent_assertions']=int(n.latent.sum())
    r['note_nan_values']=int(n.value.str.lower().isin(['nan','none','']).sum())
    r['note_claims_passed']=int(n.value.str.contains(r'\bpassed\b|\bverified\b',case=False).sum()+n.note.str.contains(r'\bverified\b',case=False).sum())
    a=asserts(rev); r['plain_asserts_total']=int(a.plain_asserts.sum()) if len(a) else 0
    r['plain_asserts_by_file']=a.to_dict('records')
    r['run_id_field']='run_id' in d.columns
    r['span']=[d.timestamp.min(), d.timestamp.max()]
    res[name]=r
    p.to_csv(D+f"results/pass_coded_{name}.csv",index=False)
    n.to_csv(D+f"results/note_coded_{name}.csv",index=False)
# cross-run drift of required checks
j=pd.read_csv(D+"ledger_jul.csv"); o=pd.read_csv(D+"ledger_oct.csv")
K=lambda x:set(zip(x.step,x.metric))
pj,po=K(j[j.status=='PASS']),K(o[o.status=='PASS'])
res['drift']=dict(july_required=len(pj), october_required=len(po), retained=len(pj&po),
    retired=sorted(map(list,pj-po)), added=len(po-pj), status_changes=0)
json.dump(res, open(D+"results/audit.json","w"), indent=1, default=str)
print(json.dumps(res, indent=1, default=str)[:6000])
