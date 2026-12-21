"""Context ladder: for each model, load at rising windows; record GPU share, memory, empty-chat speed
and speed with the chat ~half full. Stops a model's ladder at the first window that spills off the cards.
Usage: ladder.py <out_dir> model:size,size,...  [model:...]"""
import json, os, sys, time, urllib.request, subprocess
BASE="http://127.0.0.1:11499"; OUT=sys.argv[1]; os.makedirs(OUT,exist_ok=True)
def api(p,b=None,t=3600):
    d=json.dumps(b).encode() if b is not None else None
    return json.loads(urllib.request.urlopen(urllib.request.Request(BASE+p,data=d,headers={"Content-Type":"application/json"}),timeout=t).read())
def unload():
    for m in api("/api/ps").get("models",[]): api("/api/generate",{"model":m["name"],"keep_alive":0})
    time.sleep(8)
def smi(): return subprocess.run(["nvidia-smi","--query-gpu=index,memory.used","--format=csv,noheader"],capture_output=True,text=True).stdout.strip().replace("\n","; ")
PROSE="Write a detailed explanation of how a refrigerator works, in plain words."
PARA=("The harbour authority keeps a ledger of every vessel that enters the port, noting its cargo, its crew, the weather on arrival and any repairs ordered. "
      "Entry %d was made on a grey morning when the tide was low and the cranes stood idle; the clerk recorded a cargo of timber, nine crew, and a cracked rudder. ")
def run(model,ctx,fill):
    opt={"num_ctx":ctx,"num_predict":120,"temperature":0}
    if fill:
        n=0; parts=[]
        target=int(min(ctx*0.5,100000)/38)  # ~38 tokens per paragraph
        parts=[PARA%i for i in range(target)]
        prompt="\n".join(parts)+"\n\nIn one sentence, what was recorded in entry 3?"
    else: prompt=PROSE
    t=time.time()
    r=api("/api/generate",{"model":model,"prompt":prompt,"stream":False,"think":False,"options":opt})
    w=len((r.get("response") or "").split()); es=r["eval_duration"]/1e9
    return {"prompt_tokens":r.get("prompt_eval_count"),"prefill_s":round(r.get("prompt_eval_duration",0)/1e9,1),"words_s":round(w/es,1) if es else 0,"tok_s":round(r["eval_count"]/es,1) if es else 0,"total_s":round(time.time()-t,1)}
for spec in sys.argv[2:]:
    model,sizes=spec.rsplit(":",1); model=model.replace("@",":") if False else model
    slug="".join(c if c.isalnum() else "_" for c in model); res=[]
    print("=== LADDER",model,time.strftime("%H:%M:%S"),flush=True)
    for ctx in [int(s) for s in sizes.split(",")]:
        try:
            unload(); t=time.time(); api("/api/generate",{"model":model,"options":{"num_ctx":ctx}}); load=round(time.time()-t,1)
            p=api("/api/ps")["models"][0]; gpu=round(100*p["size_vram"]/p["size"])
            row={"window":ctx,"load_s":load,"size_gb":round(p["size"]/1e9,1),"vram_gb":round(p["size_vram"]/1e9,1),"gpu_pct":gpu,"cards_mib":smi()}
            run(model,ctx,False)  # warm
            row["empty"]=[run(model,ctx,False) for _ in range(2)]
            if gpu>=97: row["half_full"]=run(model,ctx,True)
        except Exception as e:
            row={"window":ctx,"error":repr(e)[:200]}
        res.append(row); print("ROW",json.dumps(row),flush=True)
        json.dump({"model":model,"rows":res},open(os.path.join(OUT,"ladder-%s.json"%slug),"w"),indent=1)
        if "error" in row or row.get("gpu_pct",100)<97: break
unload(); print("LADDER DONE",flush=True)
