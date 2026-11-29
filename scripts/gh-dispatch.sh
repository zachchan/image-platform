#!/bin/bash
# Dispatch a workflow_dispatch run and return its run id, taken from the
# URL that `gh workflow run` itself prints (NOT from `gh run list`).
#
# Background (2026-11-29 batch 33): the new run takes 30-60s to appear in
# the list API, and two drivers dispatching in parallel repeatedly grabbed
# each other's run id from `gh run list --limit 1` (fallback "newest run").
# The wait then tracked the wrong run; only the registry verification
# saved correctness. `gh run list` must no longer be used for attribution.
#
# Mechanism (verified against cli/cli source pkg/cmd/workflow/run/run.go,
# trunk, and the installed gh 2.102.0 binary strings): the dispatch POST
# sends `return_run_details: true`; github.com answers 200 with
# workflow_run_id / run_url / html_url. In non-TTY mode (the drivers always
# capture output, so non-TTY) gh prints exactly one line: the html_url,
# e.g. https://github.com/zachchan/image-platform/actions/runs/46217409378
# In TTY mode it prints the same URL plus hint lines. If the API answers
# 204 (no run details), gh prints no URL.
#
# Usage (callers must set REPO and GH_TOKEN first, as the batch drivers do):
#   source scripts/gh-dispatch.sh
#   if ! run_id=$(dispatch_workflow sync-image.yml "source=$src" "name=$name"); then
#     log "DISPATCH FAILED for $name -- skipping, will retry next run"
#     continue
#   fi
# Prints the numeric run id on stdout; all diagnostics go to stderr.
# Returns 1 when gh fails, when no run URL is printed, or when the run
# cannot be confirmed by id afterwards. Never falls back to `gh run list`.
dispatch_workflow() {
  local workflow="$1"; shift
  local args=() a
  for a in "$@"; do args+=(-f "$a"); done
  local out url run_id
  if ! out=$(gh workflow run "$workflow" --repo "$REPO" "${args[@]}" 2>&1); then
    echo "dispatch_workflow: gh workflow run $workflow failed: $out" >&2
    return 1
  fi
  url=$(printf '%s\n' "$out" | grep -oE 'https://github\.com/[^[:space:]]*/actions/runs/[0-9]+' | head -n 1)
  if [ -z "$url" ]; then
    echo "dispatch_workflow: dispatch accepted but gh printed no run URL (output was: $out)" >&2
    return 1
  fi
  run_id="${url##*/}"
  echo "dispatch_workflow: $workflow -> run $run_id ($url)" >&2
  # Sanity: the run must be retrievable by id right away (the dispatch
  # response itself carried this id, so a lookup failure means something
  # is wrong with the id, not that the run is "not listed yet").
  # Retry twice; a persistent failure fails loudly with the URL in the log.
  local attempt=0
  while [ "$attempt" -lt 3 ]; do
    if gh run view "$run_id" --repo "$REPO" --json databaseId --jq '.databaseId' >/dev/null 2>&1; then
      printf '%s\n' "$run_id"
      return 0
    fi
    attempt=$((attempt + 1))
    sleep 10
  done
  echo "dispatch_workflow: run $run_id ($url) cannot be confirmed via gh run view after 3 tries; NOT falling back to run list" >&2
  return 1
}
