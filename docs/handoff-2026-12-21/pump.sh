#!/bin/sh
# Merge pump: no model. Every 10 min, for each open non-draft PR with auto-merge on:
#  - BEHIND main and not conflicting -> merge main in (GitHub update-branch) so CI re-runs
#  - latest CI run failed on a commit not retried yet -> re-run only the failed jobs once
# Stops after 48 rounds (8 h) or when pump.stop exists. Logs to pump.log.
cd "C:/Users/pcadmin/Documents/Jarvis github/Epic-Jarvis-main" || exit 1
touch .dsh-scratch/pump-retried.txt
i=0
while [ $i -lt 48 ] && [ ! -f .dsh-scratch/pump.stop ]; do
  i=$((i+1)); echo "== round $i $(date +%H:%M)" >> .dsh-scratch/pump.log
  gh pr list --state open --limit 100 --json number,isDraft,headRefName,headRefOid,autoMergeRequest,mergeStateStatus \
    --jq '.[]|select(.isDraft==false and .autoMergeRequest!=null)|"\(.number) \(.mergeStateStatus) \(.headRefOid) \(.headRefName)"' > .dsh-scratch/pump-list.txt 2>>.dsh-scratch/pump.log
  while read n st sha br; do
    if [ "$st" = "BEHIND" ]; then
      m=$(gh api -X PUT repos/darknight11ish/Epic-Jarvis/pulls/$n/update-branch -f expected_head_sha="$sha" --jq .message 2>&1 | head -1)
      echo "#$n BEHIND -> update-branch: $m" >> .dsh-scratch/pump.log
    elif [ "$st" = "BLOCKED" ] || [ "$st" = "UNSTABLE" ]; then
      if ! grep -q "$sha" .dsh-scratch/pump-retried.txt; then
        r=$(gh run list --branch "$br" --workflow ci.yml --limit 1 --json databaseId,conclusion,headSha --jq '.[0]|"\(.databaseId) \(.conclusion) \(.headSha)"' 2>/dev/null)
        rid=$(echo $r | cut -d' ' -f1); rc=$(echo $r | cut -d' ' -f2); rs=$(echo $r | cut -d' ' -f3)
        if [ "$rc" = "failure" ] && [ "$rs" = "$sha" ]; then
          gh run rerun $rid --failed >/dev/null 2>&1 && echo "#$n failed CI -> re-ran failed jobs ($rid)" >> .dsh-scratch/pump.log
          echo "$sha" >> .dsh-scratch/pump-retried.txt
        fi
      fi
    fi
  done < .dsh-scratch/pump-list.txt
  sleep 600
done
echo "pump ended $(date +%H:%M)" >> .dsh-scratch/pump.log
