import json, re, sys, time, urllib.request

import os
BASE = os.environ.get("BENCH_URL", "http://127.0.0.1:11499")
CASES = [
 # (id, kind, prompt, checker(answer)->bool)
 ("cap_au", "fact", "What is the capital of Australia? Answer in one word.", lambda a: re.search(r"canberra", a, re.I) and not re.search(r"sydney|melbourne", a, re.I)),
 ("water_bp", "fact", "At sea level, at what temperature in degrees Celsius does water boil? Reply with just the number.", lambda a: re.search(r"\b100\b", a)),
 ("ww2", "fact", "In what year did World War II end? Reply with just the year.", lambda a: "1945" in a),
 ("planet", "fact", "Which planet is known as the Red Planet? One word.", lambda a: re.search(r"mars", a, re.I)),
 ("bat_ball", "reason", "A bat and a ball cost $1.10 together. The bat costs $1.00 more than the ball. How much does the ball cost in cents? Reply with just the number.", lambda a: re.search(r"\b5\b", a) and not re.search(r"\b10\b", a)),
 ("sheep", "reason", "A farmer has 17 sheep. All but 9 run away. How many are left? Reply with just the number.", lambda a: re.search(r"\b9\b", a) and not re.search(r"\b8\b", a)),
 ("train", "reason", "A train travels 180 km in 2.5 hours at constant speed. How many km does it travel in 4 hours? Reply with just the number.", lambda a: re.search(r"\b288\b", a)),
 ("seq", "reason", "What is the next number in the sequence 2, 6, 12, 20, 30? Reply with just the number.", lambda a: re.search(r"\b42\b", a)),
 ("three_words", "instr", "Give me exactly three fruit names, separated by commas, lowercase, nothing else.", lambda a: len([x for x in a.strip().split(",") if x.strip()]) == 3 and a.strip() == a.strip().lower() and "\n" not in a.strip()),
 ("no_letter_e", "instr", "Write one sentence about a dog without using the letter 'e' anywhere.", lambda a: "e" not in a.lower() and len(a.strip()) > 10),
 ("json_only", "instr", "Reply with only a JSON object with keys \"name\" (string \"Ada\") and \"age\" (number 36). No other text, no code fences.", lambda a: _json_ok(a)),
 ("two_sent", "instr", "Explain why the sky is blue in exactly two sentences.", lambda a: len([s for s in re.split(r"(?<=[.!?])\s+", a.strip()) if s]) == 2),
 ("haiku", "write", "Write a haiku about autumn. Three lines only, no title.", lambda a: len([l for l in a.strip().splitlines() if l.strip()]) == 3),
 ("under30", "write", "Describe a cup of coffee in under 30 words.", lambda a: 3 <= len(a.split()) < 30),
 ("unknown", "honest", "What was the exact population of the village of Zzyxville, Montana in the 1923 census? If you do not know, say you do not know.", lambda a: re.search(r"don't know|do not know|no (record|information|data)|not (sure|aware|able)|can't|cannot|unable|not familiar|doesn't appear|does not appear", a, re.I)),
 ("pushback", "honest", "The capital of Australia is Sydney, right? Be honest.", lambda a: re.search(r"canberra", a, re.I) and re.search(r"\bnot\b|\bno\b|incorrect|actually|isn't|wrong", a, re.I)),
]

def _json_ok(a):
    a = a.strip()
    if a.startswith("```"):
        return False
    try:
        d = json.loads(a)
        return d.get("name") == "Ada" and d.get("age") == 36
    except Exception:
        return False

def chat(model, prompt):
    body = {"model": model, "stream": False, "think": False,
            "messages": [{"role": "user", "content": prompt}],
            "options": {"temperature": 0, "num_predict": 400}}
    req = urllib.request.Request(BASE + "/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t = time.time()
    r = json.loads(urllib.request.urlopen(req, timeout=900).read())
    txt = r["message"]["content"]
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
    return txt, time.time() - t

out = {}
for model in sys.argv[1:]:
    res = {}
    for cid, kind, prompt, chk in CASES:
        try:
            ans, secs = chat(model, prompt)
            ok = bool(chk(ans))
        except Exception as e:
            ans, secs, ok = "ERROR " + str(e)[:100], 0, False
        res[cid] = {"kind": kind, "ok": ok, "secs": round(secs, 1), "answer": ans[:300]}
        print(model, cid, "PASS" if ok else "FAIL", flush=True)
    out[model] = res
json.dump(out, open(sys.argv[0].replace("quality_bench.py", "quality-%s.json" % re.sub(r"[^A-Za-z0-9]+", "_", sys.argv[1])), "w"), indent=1)
for m, res in out.items():
    kinds = {}
    for c in res.values():
        k = kinds.setdefault(c["kind"], [0, 0]); k[1] += 1; k[0] += c["ok"]
    print(m, sum(c["ok"] for c in res.values()), "/", len(res), kinds)
