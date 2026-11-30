from pathlib import Path
import json
p = Path("backend/test_tool_text.py")
t = p.read_text(encoding="utf-8")
old = '''                   "github_open_pr": 500, "github_edit_pr": 420,
'''
new = '''                   # RAISED 500 -> 920 on 2026-11-30 (PR-G2), by the same rule
                   # the fix tool's two raises above used, for the same reason:
                   # `github_open_pr` now shares `github_fix_and_push`'s local
                   # stages - read, write, edit and check - so its schema carries
                   # the path/content/edits/message arguments and the stage list
                   # (measured 889 on this tree). Paid only when the `github`
                   # group is opened, never on every turn.
                   "github_open_pr": 920, "github_edit_pr": 420,
'''
assert old in t, "budget anchor"
t = t.replace(old, new, 1)
p.write_text(t, encoding="utf-8")
print("budget raised")

import sys
sys.path.insert(0, "backend")
import jarvis_agent as AG
rows = [AG.TOOLS[n].schema() for n in AG.TOOLS if n != "browser_control"]
raw = Path("tools/tool_eval/jarvis_tools.json").read_text(encoding="utf-8")
trailing = "\n" if raw.endswith("\n") else ""
ascii_only = "\\u" in raw
text = json.dumps(rows, ensure_ascii=ascii_only, indent=1) + trailing
Path("tools/tool_eval/jarvis_tools.json").write_text(text, encoding="utf-8")
print("saved copy re-taken:", len(rows), "schemas")
