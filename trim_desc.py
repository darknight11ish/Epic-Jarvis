from pathlib import Path
p = Path("backend/jarvis_agent.py")
t = p.read_text(encoding="utf-8")
start = t.find('"github_open_pr": Tool(')
end = t.find('"github_workflow": Tool(', start)
assert start > 0 and end > start
block = t[start:end]
# replace only the description string inside this block
old_start = block.find('"Open ONE pull request for a new branch Jarvis prepares')
old_end = block.find(',\n        {"type": "object", "properties": {', old_start)
assert old_start > 0 and old_end > old_start
new_desc = ('"Open ONE pull request for a new branch Jarvis prepares, with the same '
            'local stages as github_fix_and_push. \\"prepare\\" copies the repository '
            'at a base branch into a scratch folder on this PC and makes a NEW '
            'branch there. \\"read\\" shows one file (no card). \\"write\\" or \\"edit\\" '
            'changes ONE file in that copy and commits it, on its own card showing '
            'the exact change. \\"check\\" runs the repository\\'s own checks inside it '
            'on its own card. \\"open\\" shows every commit, every changed file, that '
            'check result, the draft flag, the exact push command, the title and the '
            'whole body, then pushes that ONE new branch and opens the pull request '
            '- refusing until those checks passed for the exact commit it would '
            'push. Never a force-push, never a delete."')
block = block[:old_start] + new_desc + block[old_end:]
t = t[:start] + block + t[end:]
p.write_text(t, encoding="utf-8")
print("description trimmed")
