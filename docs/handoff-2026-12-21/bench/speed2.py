"""Corrected speed run. Per model: 'idle' = after 45 s of rest, a new short question, long answer
(what a chat feels like after a pause); 'warm' = the same right after reading a long text;
'full' = chat ~half full with a long answer. New prompts every time, 2 repeats, peak card clock noted."""
import json,time,urllib.request,subprocess,threading,random
exec(open("ladder.py").read().split("for spec in")[0].replace("sys.argv[1]",'"out-speed2"'))
def clocks():
    return [int(x) for x in subprocess.run(["nvidia-smi","--query-gpu=clocks.sm","--format=csv,noheader,nounits"],capture_output=True,text=True).stdout.split()]
def call(m,ctx,prompt):
    seen=[];stop=threading.Event()
    def s():
        while not stop.is_set(): seen.append(clocks()); time.sleep(0.7)
    th=threading.Thread(target=s);th.start()
    try: r=api("/api/generate",{"model":m,"prompt":prompt,"stream":False,"think":False,"options":{"num_ctx":ctx,"num_predict":200,"temperature":0}})
    finally: stop.set();th.join()
    es=r["eval_duration"]/1e9
    return {"tok_s":round(r["eval_count"]/es,1),"out":r["eval_count"],"prompt":r.get("prompt_eval_count"),"clk_mid":sorted(max(c) for c in seen)[len(seen)//2] if seen else None}
LIST=[("gemma4:26b-a4b-it-qat",32768),("huihui_ai/qwen3-abliterated:30b-a3b-instruct-2507-q4_K_M",32768),("orcarouter/Qwen4-35B-A3B-abliterated:mix-31g",32768),
 ("qwen3-coder-30b-a3b-ud-q3-k-xl",49152),("qwen3.5:9b",196608),("qwen3.5:4b",196608),("gemma4:12b-it-qat",49152),("qwen4-35b-a3b-ud-iq4_xs",32768),
 ("medgemma:27b",32768),("medgemma2:26b",16384),("medgemma2:26b",32768)]
res=[]
for m,ctx in LIST:
    row={"model":m,"window":ctx}
    try:
        unload(); api("/api/generate",{"model":m,"options":{"num_ctx":ctx}})
        p=api("/api/ps")["models"][0]; row["gpu_pct"]=round(100*p["size_vram"]/p["size"])
        full="\n".join(PARA%i for i in range(int(min(ctx*0.5,30000)/38)))
        call(m,ctx,PROSE)
        row["idle"],row["warm"],row["full"]=[],[],[]
        for i in range(2):
            time.sleep(45); row["idle"].append(call(m,ctx,f"(q {random.random()}) "+PROSE))
            row["full"].append(call(m,ctx,f"(run {random.random()})\n"+full+"\n\n"+PROSE))
            row["warm"].append(call(m,ctx,f"(q {random.random()}) "+PROSE))
    except Exception as e: row["error"]=repr(e)[:200]
    res.append(row); print("ROW",json.dumps(row),flush=True); json.dump(res,open("out-speed2.json","w"),indent=1)
unload(); print("SPEED DONE",flush=True)
