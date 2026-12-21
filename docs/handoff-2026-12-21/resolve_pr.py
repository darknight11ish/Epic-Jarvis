"""No-model conflict resolver for PRs that clash only in the three shared lists.
usage: python resolve_pr.py <pr-number> [--push]
Merges origin/main into the PR branch in its own worktree. If the only conflicts are
feature-directory.js, its fixture (both generated: re-run tools/gen_feature_directory.py)
and test_self_answers.py's row-count line (keep both sides' comments, set the number to what
the registry really holds), it finishes the merge, runs the checks, and pushes."""
import subprocess,sys,re,json,os,shutil
REPO="C:/Users/pcadmin/Documents/Jarvis github/Epic-Jarvis-main"
def sh(cmd,cwd,check=False):
    r=subprocess.run(cmd,cwd=cwd,capture_output=True,text=True,encoding="utf-8",errors="replace",env={**os.environ,"JARVIS_BACKEND":""})
    return r
n=sys.argv[1]; push="--push" in sys.argv
br=json.loads(sh(["gh","pr","view",n,"--json","headRefName"],REPO).stdout)["headRefName"]
wt=f"C:/Users/pcadmin/Documents/Jarvis github/res-{n}"
if os.path.exists(wt): sh(["git","worktree","remove","--force",wt],REPO)
sh(["git","fetch","-q","origin","main",br],REPO)
r=sh(["git","worktree","add","-q","--detach",wt,f"origin/{br}"],REPO); 
if r.returncode: print("worktree failed",r.stderr); sys.exit(2)
m=sh(["git","merge","--no-commit","origin/main"],wt)
conf=sh(["git","diff","--name-only","--diff-filter=U"],wt).stdout.split()
ALLOWED={"jarvis-desktop/src/feature-directory.js","jarvis-desktop/tests/fixtures/feature-directory.json","backend/test_self_answers.py"}
if set(conf)-ALLOWED:
    print(f"#{n}: REAL conflicts, not mine:",sorted(set(conf)-ALLOWED)); sh(["git","merge","--abort"],wt); sh(["git","worktree","remove","--force",wt],REPO); sys.exit(1)
for f in conf:
    if f.endswith("feature-directory.js") or f.endswith("feature-directory.json"):
        sh(["git","checkout","--ours",f],wt)
if True:
    g=sh([sys.executable,"-B","tools/gen_feature_directory.py"],wt); print("gen:",g.returncode,g.stdout[-120:],g.stderr[-200:])
p=os.path.join(wt,"backend/test_self_answers.py")
if "backend/test_self_answers.py" in conf:
    s=open(p,encoding="utf-8",newline="").read(); nl="\r\n" if "\r\n" in s else "\n"; s=s.replace("\r\n","\n")
    pat=re.compile(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n",re.S)
    def rep(m):
        a=m.group(1).split("\n"); b=m.group(2).split("\n")
        com=[l for l in a+b if l.strip().startswith("#")]
        seen=[]; [seen.append(l) for l in com if l not in seen]
        chk=[l for l in a if "registry's own row count is" in l]
        return "\n".join(seen+chk[:1])+"\n"+"\n".join(l for l in a if l not in com and l not in chk)+("\n" if any(l not in com and l not in chk and l for l in a) else "")
    s=pat.sub(rep,s); open(p,"w",encoding="utf-8",newline="").write(s.replace("\n",nl) if nl=="\r\n" else s)
    # learn the real count
    for _ in range(3):
        t=sh([sys.executable,"-B","backend/test_self_answers.py"],wt); out=t.stdout+t.stderr
        mm=re.search(r"FAIL[^\n]*registry's own row count is (\d+)[^\n]*\n\s*(\d+)",out)
        if not mm: break
        old,new=mm.group(1),mm.group(2)
        s=open(p,encoding="utf-8",newline="").read()
        s=s.replace(f"the registry's own row count is {old}\", registry_rows == {old}",f"the registry's own row count is {new}\", registry_rows == {new}")
        open(p,"w",encoding="utf-8",newline="").write(s)
sh(["git","add","-A"],wt)
res={}
for t in ["backend/test_self_answers.py","backend/test_feature_catalogue.py"]:
    if os.path.exists(os.path.join(wt,t)):
        r=sh([sys.executable,"-B",t],wt); res[t]=(r.returncode,(r.stdout.strip().splitlines() or [""])[-1][:80])
print("checks:",res)
bad=[t for t,(c,_) in res.items() if c]
if bad: print(f"#{n}: checks fail, NOT committed:",bad); sys.exit(3)
sh(["git","commit","-q","-m",f"Merge main into {br} (shared lists: regenerated the feature directory, row count set to what the registry holds)\n\nCo-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"],wt)
if push:
    r=sh(["git","push","-q","origin",f"HEAD:{br}"],wt); print("push:",r.returncode,r.stderr[-150:])
print(f"#{n}: resolved")
