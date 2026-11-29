#!/bin/bash
# Sync batch 33-D (Phase 2): images already in CNB -> GHCR (+GitLab) via the
# GitHub workflow, with source=CNB ref (cf-prober precedent; GHCR PAT lacks
# packages:write so VPS cannot push GHCR directly).
# Resumable: verifies first, skips complete images and CNB-missing ones.
# Manifest source-field patching for pinned images is a separate final step.
# Usage: nohup bash sync-batch-33d.sh > sync-batch-33d.out 2>&1 &
set -u
export GH_TOKEN=$(cat /home/hatch/keys-1009118848/github-pat-image-platform-ci)
REPO="zachchan/image-platform"
cd ~/workspace/image-platform || exit 1
# run_id comes from the dispatch URL gh itself prints (scripts/gh-dispatch.sh);
# never from `gh run list` (see that file for why the list lookup is wrong).
source scripts/gh-dispatch.sh
LOG=~/workspace/image-platform/sync-batch-33d.log
: > "$LOG"
VPS=~/workspace/cf-tgproxy/homeline/vps.sh

log() { echo "$(date -u +%H:%M:%S) $*" | tee -a "$LOG"; }

verify_raw() { # name tag
  "$VPS" ssh "bash /root/verify-image.sh $1 $2" 2>&1
}

wait_run() { # run_id, timeout_minutes -> 0 if conclusion=success
  local run_id="$1" timeout_min="${2:-25}" waited=0 st=""
  while [ "$waited" -lt "$timeout_min" ]; do
    sleep 30; waited=$((waited+1))
    st=$(gh run view "$run_id" --repo "$REPO" --json status,conclusion --jq '"\(.status)/\(.conclusion // "-")"' 2>/dev/null || echo "?/?")
    case "$st" in
      completed/success) return 0 ;;
      completed/*) log "run $run_id concluded: $st"; return 1 ;;
    esac
    if [ $((waited % 10)) = 0 ]; then log "run $run_id still $st (${waited}m)"; fi
  done
  log "run $run_id TIMEOUT after ${timeout_min}m (last: $st)"
  return 1
}

backfill_and_poll() { # name tag timeout_minutes
  local name="$1" tag="$2" timeout_min="${3:-30}"
  log "BACKFILL START $name:$tag (detached on VPS, timeout ${timeout_min}m)"
  "$VPS" ssh "nohup bash /root/backfill-image.sh $name $tag > /root/backfill-$name-$tag.log 2>&1 & echo backfill-pid=\$!" >> "$LOG" 2>&1
  local waited=0 vout=""
  while [ "$waited" -lt "$timeout_min" ]; do
    sleep 60; waited=$((waited+1))
    vout=$(verify_raw "$name" "$tag")
    if echo "$vout" | grep '^gitlab ' | grep -q ' OK'; then
      echo "$vout" | tee -a "$LOG"
      log "BACKFILL $name:$tag OK after ${waited}m"
      return 0
    fi
    if [ $((waited % 10)) = 0 ]; then log "backfill $name:$tag still waiting ${waited}m"; fi
  done
  log "BACKFILL $name:$tag TIMEOUT after ${timeout_min}m — retry later"
  return 1
}

# name tag  (source is always the CNB ref for this phase)
images=(
  "workbuddy2api-hub latest"
  "agentes latest"
  "chrome latest"
  "pgvector 0.8.7-pg18"
  "intranet-monitor 1.0"
  "ai-panel 20261117-sharp-arm64"
  "ai-panel-desk 20261117-sharp-arm64"
  "npu-load-gen 2.4.0"
  "homeline-gw v2"
  "homeline-gw v2-amd64"
  "mattermost-team 12.1.0-arm64"
  "exam-app latest"
  "worktools latest"
  "cf-prober 1.3.1-arm64-local"
  "cf-prober 1.3.1-amd64-local"
  "minio-local RELEASE.2024-01-01T16-36-33Z"
  "dify-plugin-daemon 0.6.15-local"
  "docker-wechat-sogou-pinyin latest"
  "openlist v4.2.10"
)

for entry in "${images[@]}"; do
  name="${entry%% *}"; tag="${entry##* }"
  src="docker.cnb.cool/bin_404/image-platform/${name}:${tag}"
  log "=== $name:$tag (from CNB) ==="
  VOUT=$(verify_raw "$name" "$tag")
  echo "$VOUT" | tee -a "$LOG"
  N_OK=$(echo "$VOUT" | grep -c ' OK ' || true)
  N_DIGESTS=$(echo "$VOUT" | grep ' OK ' | awk '{print $3}' | sort -u | wc -l)
  CNB_OK=$(echo "$VOUT" | grep '^cnb ' | grep -c ' OK' || true)
  GHCR_OK=$(echo "$VOUT" | grep '^ghcr ' | grep -c ' OK' || true)
  GITLAB_OK=$(echo "$VOUT" | grep '^gitlab ' | grep -c ' OK' || true)
  if [ "$N_OK" = "3" ] && [ "$N_DIGESTS" = "1" ]; then
    log "SKIP $name:$tag already complete, digest consistent"
    continue
  fi
  if [ "$CNB_OK" = "0" ]; then
    log "CNB-MISSING $name:$tag — not in CNB yet, skip for now (re-run later)"
    continue
  fi
  if [ "$GHCR_OK" = "1" ] && [ "$GITLAB_OK" = "0" ]; then
    log "only GitLab missing for $name:$tag — backfill only"
    backfill_and_poll "$name" "$tag" 30 || true
    continue
  fi
  if ! run_id=$(dispatch_workflow sync-image.yml "source=$src" "name=$name" 2>>"$LOG"); then
    log "DISPATCH FAILED for $name:$tag -- skipping, will retry next run"
    continue
  fi
  log "run_id=$run_id"
  if wait_run "$run_id" 25; then
    log "RUN $name run=$run_id conclusion=SUCCESS"
  else
    log "RUN $name run=$run_id conclusion=FAILED-or-TIMEOUT (verify will tell)"
  fi
  sleep 5
  VOUT=$(verify_raw "$name" "$tag")
  echo "$VOUT" | tee -a "$LOG"
  if echo "$VOUT" | grep '^gitlab ' | grep -q 'MISSING'; then
    log "GITLAB MISSING for $name:$tag — backfilling from CNB"
    backfill_and_poll "$name" "$tag" 30 || true
    VOUT=$(verify_raw "$name" "$tag")
    echo "$VOUT" | tee -a "$LOG"
  fi
  DIGESTS=$(echo "$VOUT" | grep ' OK ' | awk '{print $3}' | sort -u | wc -l)
  log "VERIFY $name:$tag distinct_digests=$DIGESTS"
  sleep 5
done
log "ALL 19 PHASE-2 WORKFLOW SYNCS DONE"
