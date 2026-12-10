"""Derive, from source code at a given revision, which pipeline stage writes each ledger step id."""
import re, subprocess, sys, json, pandas as pd
from paths import PIPELINE_REPO as REPO
def git(*a): return subprocess.run(["git","-C",REPO,*a],capture_output=True,text=True).stdout
def stages(rev):
    src=git("show",f"{rev}:study_long/main.py")
    return re.findall(r'^\s*\("([A-Za-z0-9_]+)",\s*"[^"]*",\s*"([0-9a-z_]+\.py)"\)',src,re.M)
def stage_map(rev, ledger_csv):
    st=stages(rev)
    d=pd.read_csv(ledger_csv)
    srcs={name:git("show",f"{rev}:study_long/scripts/{f}") for name,f in st}
    out={}
    for step in d.step.unique():
        pat=re.compile(r'["\']'+re.escape(step)+r'["\']')
        # also f-string prefix match e.g. f"A.{k}" not resolvable; record literal hits only
        hits=[name for name,s in srcs.items() if pat.search(s)]
        out[step]=hits
    return st,out
if __name__=="__main__":
    rev,led=sys.argv[1],sys.argv[2]
    st,m=stage_map(rev,led)
    print([s for s,_ in st])
    for k,v in m.items(): print(k,v)
