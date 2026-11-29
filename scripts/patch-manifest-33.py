#!/usr/bin/env python3
"""Final manifest patch for batch 33.

- Sets the true upstream `source` for the digest-pinned images (the Phase-2
  workflow runs record the CNB ref as source; pinned images should show
  their real upstream).
- Adds a missing `pull.gitlab` address for entries whose GitLab copy was
  backfilled afterwards (listed in verify-33-final.tsv as name<TAB>tag<TAB>gitlab-ok).
- Never touches `offline` or `digest`.

Usage: python3 scripts/patch-manifest-33.py verify-33-final.tsv [--manifest site/images.json]
"""
import importlib.util
import json
import os
import re
import sys

PINNED_SOURCE = {
    ("workbuddy2apiHub", "latest"): "ghcr.io/niyouqianma/workbuddy2api-hub:latest",
    ("agentes", "latest"): "ghcr.io/agentes-chat/agentes:latest",
    ("chrome", "latest"): "lscr.io/linuxserver/chrome:latest",
    ("pgvector", "0.8.7-pg18"): "pgvector/pgvector:0.8.7-pg18",
    ("dockerWechatSogouPinyin", "latest"): "ghcr.io/xiaoheicat/docker-wechat-sogou-pinyin:latest",
    ("openlist", "v4.2.10"): "openlistteam/openlist:v4.2.10",
}

# No hand-written name map here (2026-11-29 batch 33 lesson): this script's
# old 2-entry REGISTRY_NAME wrote the camelCase display name into pull.gitlab
# for 18 entries (e.g. .../aiPanel:... -- no such repo in GitLab), fixed only
# afterwards by fix-gitlab-paths-33.py. The registry repo name is now derived
# from the entry's own pull.cnb address, which update-manifest.py already
# built from the real hyphenated name. Fallback is update-manifest.py's full
# reverse map (the single source of truth), never a local copy. The import
# is resolved relative to this file, not the working directory, so the
# script also works with --manifest pointing elsewhere.
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "upd", os.path.join(_SCRIPT_DIR, "update-manifest.py"))
upd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upd)
REGISTRY_NAME = upd.REGISTRY_NAME  # camelCase -> hyphenated registry name


def registry_name_for(img):
    cnb = img.get("pull", {}).get("cnb", "")
    m = re.search(r"image-platform/([^:/]+):", cnb)
    if m:
        return m.group(1)
    return REGISTRY_NAME.get(img.get("name"), img.get("name"))


def main():
    verify_path = sys.argv[1]
    manifest_path = "site/images.json"
    if "--manifest" in sys.argv:
        manifest_path = sys.argv[sys.argv.index("--manifest") + 1]
    gitlab_ok = set()
    with open(verify_path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 3 and parts[2] == "gitlab-ok":
                gitlab_ok.add((parts[0], parts[1]))

    p = manifest_path
    d = json.load(open(p, encoding="utf-8"))
    changed = []
    for img in d["images"]:
        key = (img.get("name"), img.get("tag"))
        if key in PINNED_SOURCE and img.get("source") != PINNED_SOURCE[key]:
            img["source"] = PINNED_SOURCE[key]
            changed.append(f"source {key[0]}:{key[1]}")
        if key in gitlab_ok:
            reg = registry_name_for(img)
            want = f"146.235.207.70:55592/root/image-platform/{reg}:{key[1]}"
            if img.get("pull", {}).get("gitlab") != want:
                img.setdefault("pull", {})["gitlab"] = want
                changed.append(f"pull.gitlab {key[0]}:{key[1]}")
    if not changed:
        print("manifest patch: no changes")
        return 0
    json.dump(d, open(p, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    open(p, "a").write("\n")
    print("manifest patch: " + "; ".join(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
