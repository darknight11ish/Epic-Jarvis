import json, sys, time, re, urllib.request
BASE="http://127.0.0.1:11499"
rows=json.load(open("medqa200.json"))
def api(p,b,t=900):
    return json.loads(urllib.request.urlopen(urllib.request.Request(BASE+p,data=json.dumps(b).encode(),headers={"Content-Type":"application/json"}),timeout=t).read())
def ask(model,ctx,q,opts):
    letters="ABCD"
    o=opts if isinstance(opts,dict) else dict(zip(letters,opts))
    prompt=q.strip()+"\n\n"+"\n".join(f"{k}. {o[k]}" for k in sorted(o))+"\n\nAnswer with only the letter of the single best option."
    r=api("/api/generate",{"model":model,"prompt":prompt,"stream":False,"think":False,"options":{"num_ctx":ctx,"num_predict":8,"temperature":0}})
    m=re.search(r"\b([A-D])\b",(r.get("response") or "").upper()); return m.group(1) if m else None
out={}
for spec in sys.argv[1:]:
    model,ctx=spec.rsplit("@",1); ctx=int(ctx); ok=0; none=0; t=time.time()
    for r in rows:
        try: a=ask(model,ctx,r["question"],r["options"])
        except Exception as e: a=None
        if a is None: none+=1
        ok+= (a==r["answer_idx"])
        done=ok+none
    out[spec]={"correct":ok,"of":len(rows),"no_answer":none,"secs":round(time.time()-t)}
    print(spec,json.dumps(out[spec]),flush=True)
    json.dump(out,open("med_results.json","w"),indent=1)
print("MED DONE",flush=True)
