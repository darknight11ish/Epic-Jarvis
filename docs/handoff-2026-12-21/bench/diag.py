import json,time,urllib.request,subprocess,threading,random
exec(open("ladder.py").read().split("for spec in")[0].replace("sys.argv[1]",'"out-diag"'))
M,CTX="medgemma2:26b",16384
def sample(stop,out):
    while not stop.is_set():
        g=subprocess.run(["nvidia-smi","--query-gpu=clocks.sm,utilization.gpu,power.draw,temperature.gpu","--format=csv,noheader,nounits"],capture_output=True,text=True).stdout.split("\n")
        c=subprocess.run(["powershell","-NoProfile","-Command","(Get-CimInstance Win32_Processor).LoadPercentage"],capture_output=True,text=True).stdout.strip()
        out.append((g[:3],c)); time.sleep(1)
def call(label,prompt):
    out=[];stop=threading.Event();th=threading.Thread(target=sample,args=(stop,out));th.start()
    r=api("/api/generate",{"model":M,"prompt":prompt,"stream":False,"think":False,"options":{"num_ctx":CTX,"num_predict":200,"temperature":0}})
    stop.set();th.join()
    ec=r["eval_count"];es=r["eval_duration"]/1e9
    cpu=[int(x[1]) for x in out if x[1].isdigit()]
    clk=[x[0][0].split(",")[0].strip() for x in out]
    print(f"{label:16} prompt={r.get('prompt_eval_count')} out={ec} stop={r.get('done_reason')} tok/s={ec/es:.1f} cpu%={cpu} card0clk={clk[:6]} | {(r.get('response') or '')[:60]!r}",flush=True)
unload(); api("/api/generate",{"model":M,"options":{"num_ctx":CTX}})
full="\n".join(PARA%i for i in range(int(CTX*0.5/38)))
call("warm",PROSE)
for i in range(3):
    call("empty-new",f"(run {i} {random.random()}) "+PROSE)
    call("empty-same",PROSE)
    call("full-short-ans",f"(run {i} {random.random()})\n"+full+"\n\nIn one sentence, what was recorded in entry 3?")
    call("full-long-ans",f"(run {i} {random.random()})\n"+full+"\n\n"+PROSE)
unload()
