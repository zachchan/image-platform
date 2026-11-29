#!/bin/bash
# Verify one image across the three registries (run on San Jose VPS).
# Usage: verify-image.sh <name> <tag>
# Prints one line per registry: REGISTRY STATUS DIGEST ARCHS
# Frp jitter (2026-11-29 batch 33): a single GitLab check can report
# MISSING while the copy is actually there (npu-load-gen: the GitLab step
# had succeeded, one verify said MISSING, the next said OK). So an empty
# GitLab inspect is retried ONCE after 15s before MISSING is declared;
# a second empty result is a real MISSING, not jitter. CNB/ghcr are
# direct HTTPS and are not retried: an empty inspect there is real.
set -u
NAME="$1"; TAG="$2"
for reg in cnb ghcr gitlab; do
  case "$reg" in
    cnb)    REF="docker.cnb.cool/bin_404/image-platform/${NAME}:${TAG}" ;;
    ghcr)   REF="ghcr.io/zachchan/image-platform/${NAME}:${TAG}" ;;
    gitlab) REF="146.235.207.70:55592/root/image-platform/${NAME}:${TAG}" ;;
  esac
  RAW=$(skopeo inspect --raw "docker://${REF}" 2>/dev/null)
  if [ -z "$RAW" ] && [ "$reg" = "gitlab" ]; then
    sleep 15
    RAW=$(skopeo inspect --raw "docker://${REF}" 2>/dev/null)
  fi
  if [ -z "$RAW" ]; then
    echo "$reg MISSING - -"
    continue
  fi
  DIGEST=$(printf '%s' "$RAW" | sha256sum | cut -d' ' -f1)
  ARCHS=$(printf '%s' "$RAW" | python3 -c "import json,sys; d=json.load(sys.stdin); ms=d.get('manifests',[]); print(','.join(sorted({(m.get('platform') or {}).get('architecture','?') for m in ms})))" 2>/dev/null)
  echo "$reg OK sha256:$DIGEST $ARCHS"
done
