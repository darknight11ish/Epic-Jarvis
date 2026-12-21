"""Typing warm-up test: rest 45 s; optionally send a warm-up (read N tokens of text); wait D seconds
(the time between finishing typing and sending); then time a short new question. Card power noted."""
import json,time,urllib.request,subprocess,threading,random
exec(open("ladder.py").read().split("for spec in")[0].replace("sys.argv[1]",'"out-warm"'))
def power():
    return sum(float(x) for x in subprocess.run(["nvidia-smi","--query-gpu=power.draw","--format=csv,noheader,nounits"],capture_output=True,text=True).stdout.split())
def gen(m,ctx,prompt,n):
    seen=[];stop=threading.Event()
    def s():
        while not stop.is_set(): seen.append(power()); time.sleep(0.5)
    th=threading.Thread(target=s);th.start();t=time.time()
    r=api("/api/generate",{"model":m,"prompt":prompt,"stream":False,"think":False,"options":{"num_ctx":ctx,"num_predict":n,"temperature":0}})
    stop.set();th.join()
    return r,time.time()-t,(sum(seen)/len(seen) if seen else 0)
res=[]
for m,ctx in [("gemma4:26b-a4b-it-qat",32768),("medgemma2:26b",16384),("qwen3.5:9b",196608)]:
    try:
        unload(); api("/api/generate",{"model":m,"options":{"num_ctx":ctx}})
        for words in (0,500,4000):
            for delay in (1,5):
                vals=[]
                for i in range(2):
                    time.sleep(45); wt=wp=0
                    if words:
                        filler="\n".join(PARA%random.randint(1,999999) for _ in range(words//38+1))
                        _,wt,wp=gen(m,ctx,filler,1)
                    time.sleep(delay)
                    r,t,p=gen(m,ctx,f"(q {random.random()}) "+PROSE,200)
                    vals.append({"tok_s":round(r["eval_count"]/(r["eval_duration"]/1e9),1),"first_s":round((r.get("load_duration",0)+r.get("prompt_eval_duration",0))/1e9,1),"warm_s":round(wt,1),"warm_w":round(wp)})
                row={"model":m,"warmup_words":words,"delay_s":delay,"runs":vals}; res.append(row); print("ROW",json.dumps(row),flush=True)
                json.dump(res,open("out-warm.json","w"),indent=1)
    except Exception as e: print("ERR",m,repr(e)[:200],flush=True)
unload(); print("WARM DONE",flush=True)
