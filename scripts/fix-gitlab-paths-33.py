#!/usr/bin/env python3
"""Fix pull.gitlab addresses that wrongly use the camelCase manifest name.

Registry repo names are lowercase-hyphenated; the manifest `name` is camelCase.
patch-manifest-33.py only mapped 2 names back and wrote the camelCase name
into pull.gitlab for 18 entries. This script rewrites pull.gitlab (and checks
cnb/ghcr too) using update-manifest.py's full reverse REGISTRY_NAME map.
Only touches entries that already have that pull key; never touches offline/digest.
"""
import json
import os
import re
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _SCRIPT_DIR)
import importlib.util

spec = importlib.util.spec_from_file_location(
    "upd", os.path.join(_SCRIPT_DIR, "update-manifest.py"))
upd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upd)
REGISTRY_NAME = upd.REGISTRY_NAME  # camelCase -> hyphenated registry name

GITLAB_PREFIX = "146.235.207.70:55592/root/image-platform/"
CNB_PREFIX = "docker.cnb.cool/bin_404/image-platform/"
GHCR_PREFIX = "ghcr.io/zachchan/image-platform/"


def main():
    p = "site/images.json"
    d = json.load(open(p, encoding="utf-8"))
    fixed = []
    for img in d["images"]:
        name, tag = img.get("name"), img.get("tag")
        reg = REGISTRY_NAME.get(name, name)
        for key, prefix in (("gitlab", GITLAB_PREFIX), ("cnb", CNB_PREFIX), ("ghcr", GHCR_PREFIX)):
            cur = img.get("pull", {}).get(key)
            if not cur:
                continue
            m = re.search(r"image-platform/([^:]+):", cur)
            if m and m.group(1) != reg:
                want = f"{prefix}{reg}:{tag}"
                img["pull"][key] = want
                fixed.append(f"{key} {name}:{tag} -> {reg}")
    if not fixed:
        print("gitlab-path fix: no changes")
        return 0
    json.dump(d, open(p, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    open(p, "a").write("\n")
    print("gitlab-path fix: " + "; ".join(fixed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
