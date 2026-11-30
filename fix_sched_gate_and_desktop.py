from pathlib import Path

# ---- the schedule branch ----
gate = Path("jarvis-backend/jarvis_gate.py")
t = gate.read_text(encoding="utf-8")
t += '''

# The two scheduler verbs (2026-11-30, PR-S1): both change only WHEN or WHAT an
# entry already on the owner's own list says - they grant nothing and raise no
# card of their own, exactly like `cancel_scheduled` beside them - so they are
# decided under that same card-free action. Delivered by the published base and
# `tools/repair_live_backend_gaps.py`, never a new patch (owner's ruling of
# 2026-11-14).
_TOOL_ACTIONS.update({
    "snooze_scheduled": "cancel_scheduled",
    "edit_scheduled": "cancel_scheduled",
})
'''
gate.write_text(t, encoding="utf-8")
print("base jarvis_gate.py: the two scheduler rows added")

rep = Path("tools/repair_live_backend_gaps.py")
t = rep.read_text(encoding="utf-8")
old_probe = "  probes=('\"app_build_android\": \"app_build_android\"',\n  '\"app_install_android\": \"app_install_android\"'),"
new_probe = ("  probes=('\"app_build_android\": \"app_build_android\"',\n"
             "  '\"app_install_android\": \"app_install_android\"',\n"
             "  '\"snooze_scheduled\": \"cancel_scheduled\"',\n"
             "  '\"edit_scheduled\": \"cancel_scheduled\"'),")
if old_probe not in t:
    raise SystemExit("repair probes anchor missing")
t = t.replace(old_probe, new_probe, 1)
old_rows = ("  '    \"app_build_android\": \"app_build_android\",\\n'\n"
            "  '    \"app_install_android\": \"app_install_android\",\\n'\n"
            "  ),")
new_rows = ("  '    \"app_build_android\": \"app_build_android\",\\n'\n"
            "  '    \"app_install_android\": \"app_install_android\",\\n'\n"
            "  '    # The two scheduler verbs (2026-11-30, PR-S1): decided under the\\n'\n"
            "  '    # same card-free action as cancel_scheduled beside them.\\n'\n"
            "  '    \"snooze_scheduled\": \"cancel_scheduled\",\\n'\n"
            "  '    \"edit_scheduled\": \"cancel_scheduled\",\\n'\n"
            "  ),")
if old_rows not in t:
    raise SystemExit("repair rows anchor missing")
t = t.replace(old_rows, new_rows, 1)
rep.write_text(t, encoding="utf-8")
print("repair tool: the two rows join tool-actions")

# the desktop counts follow the two new switch rows
p = Path("jarvis-desktop/tests/asks-first.mjs")
t = p.read_text(encoding="utf-8")
n = t.count("items.length, 84")
t = t.replace("items.length, 84", "items.length, 86")
p.write_text(t, encoding="utf-8")
print(f"asks-first.mjs: {n} count(s) 84 -> 86")
