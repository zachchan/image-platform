#!/bin/bash
# Sync batch 33-A: 14 upstream images via GitHub workflow sync-image.yml.
# Resumable: verifies 3 registries first, skips complete images.
# GitLab backfill (NAS-local) runs detached on the VPS; manifest pull.gitlab
# patching is done once at the end, not per image (workflow commits race).
# Usage: nohup bash sync-batch-33a.sh > sync-batch-33a.out 2>&1 &
set -u
export GH_TOKEN=$(cat /home/hatch/keys-1009118848/github-pat-image-platform-ci)
REPO="zachchan/image-platform"
cd ~/workspace/image-platform || exit 1
# run_id comes from the dispatch URL gh itself prints (scripts/gh-dispatch.sh);
# never from `gh run list` (see that file for why the list lookup is wrong).
source scripts/gh-dispatch.sh
LOG=~/workspace/image-platform/sync-batch-33a.log
: > "$LOG"
VPS=~/workspace/cf-tgproxy/homeline/vps.sh

log() { echo "$(date -u +%H:%M:%S) $*" | tee -a "$LOG"; }

verify_raw() { # name tag
  "$VPS" ssh "bash /root/verify-image.sh $1 $2" 2>&1
}

wait_run() { # run_id, timeout_minutes -> 0 if conclusion=success
  local run_id="$1" timeout_min="${2:-20}" waited=0 st=""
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

# source name tag
images=(
  "nginx:alpine nginx alpine"
  "nginx:latest nginx latest"
  "postgres:16 postgres 16"
  "postgres:15-alpine postgres 15-alpine"
  "mysql:8.0 mysql 8.0"
  "caddy:alpine caddy alpine"
  "pgvector/pgvector:pg16 pgvector pg16"
  "ubuntu/squid:latest squid latest"
  "langgenius/dify-api:1.20.0 dify-api 1.20.0"
  "langgenius/dify-web:1.20.0 dify-web 1.20.0"
  "langgenius/dify-agent-backend:1.20.0 dify-agent-backend 1.20.0"
  "langgenius/dify-agent-local-sandbox:1.20.0 dify-agent-local-sandbox 1.20.0"
  "langgenius/dify-sandbox:0.2.15 dify-sandbox 0.2.15"
  "ghcr.io/huggingface/text-embeddings-inference:cpu-1.8 text-embeddings-inference cpu-1.8"
)

for entry in "${images[@]}"; do
  src="${entry%% *}"; rest="${entry#* }"; name="${rest%% *}"; tag="${rest##* }"
  log "=== $name:$tag ($src) ==="
  VOUT=$(verify_raw "$name" "$tag")
  echo "$VOUT" | tee -a "$LOG"
  N_OK=$(echo "$VOUT" | grep -c ' OK ' || true)
  N_DIGESTS=$(echo "$VOUT" | grep ' OK ' | awk '{print $3}' | sort -u | wc -l)
  GITLAB_OK=$(echo "$VOUT" | grep '^gitlab ' | grep -c ' OK' || true)
  if [ "$N_OK" = "3" ] && [ "$N_DIGESTS" = "1" ]; then
    log "SKIP $name:$tag already complete, digest consistent"
    continue
  fi
  CNB_OK=$(echo "$VOUT" | grep '^cnb ' | grep -c ' OK' || true)
  GHCR_OK=$(echo "$VOUT" | grep '^ghcr ' | grep -c ' OK' || true)
  if [ "$CNB_OK" = "1" ] && [ "$GHCR_OK" = "1" ] && [ "$GITLAB_OK" = "0" ]; then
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
  CNB_OK2=$(echo "$VOUT" | grep '^cnb ' | grep -c ' OK' || true)
  if [ "$CNB_OK2" = "0" ]; then
    # The run failed before/without the CNB copy (e.g. stuck step cancelled).
    # Backfilling from CNB is impossible; re-dispatch once and re-verify.
    log "CNB STILL MISSING for $name:$tag after run — re-dispatching once"
    if ! run_id2=$(dispatch_workflow sync-image.yml "source=$src" "name=$name" 2>>"$LOG"); then
      log "RETRY DISPATCH FAILED for $name:$tag -- leaving for final pass"
      continue
    fi
    log "retry run_id=$run_id2"
    if wait_run "$run_id2" 25; then
      log "RETRY RUN $name run=$run_id2 conclusion=SUCCESS"
    else
      log "RETRY RUN $name run=$run_id2 conclusion=FAILED-or-TIMEOUT"
    fi
    sleep 5
    VOUT=$(verify_raw "$name" "$tag")
    echo "$VOUT" | tee -a "$LOG"
  fi
  if echo "$VOUT" | grep '^gitlab ' | grep -q 'MISSING'; then
    if echo "$VOUT" | grep '^cnb ' | grep -q ' OK'; then
      log "GITLAB MISSING for $name:$tag — backfilling from CNB"
      backfill_and_poll "$name" "$tag" 30 || true
      VOUT=$(verify_raw "$name" "$tag")
      echo "$VOUT" | tee -a "$LOG"
    else
      log "GITLAB MISSING for $name:$tag but CNB also missing — leaving for final pass"
    fi
  fi
  DIGESTS=$(echo "$VOUT" | grep ' OK ' | awk '{print $3}' | sort -u | wc -l)
  log "VERIFY $name:$tag distinct_digests=$DIGESTS"
  sleep 5
done
log "ALL 14 TRACK-A WORKFLOW SYNCS DONE"
