#!/usr/bin/env python3
"""Update images.json manifest after a sync/build run.

Usage:
  python3 scripts/update-manifest.py --name frpc --tag 0.69.1 --source snowdreamtech/frpc:0.69.1

Reads the current images.json (if any), adds/updates the entry for the
given image+tag with pull addresses for CNB/GitLab/ghcr.io and the digest
(from skopeo inspect on the CNB registry when available), and writes it back.
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

MANIFEST = "images.json"


def skopeo_digest(ref):
    try:
        out = subprocess.run(
            ["skopeo", "inspect", "--format", "{{.Digest}}", f"docker://{ref}"],
            capture_output=True, text=True, timeout=120, check=True,
        )
        return out.stdout.strip()
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--source", required=True)
    args = ap.parse_args()

    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {"updated_at": "", "images": []}

    cnb_ref = f"docker.cnb.cool/bin_404/image-platform/{args.name}:{args.tag}"
    gitlab_ref = f"registry.chatgpt.us.kg/root/image-platform/{args.name}:{args.tag}"
    ghcr_ref = f"ghcr.io/zachchan/image-platform/{args.name}:{args.tag}"

    digest = skopeo_digest(cnb_ref) or skopeo_digest(gitlab_ref) or skopeo_digest(ghcr_ref)

    entry = {
        "name": args.name,
        "tag": args.tag,
        "source": args.source,
        "digest": digest,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pull": {
            "cnb": cnb_ref,
            "gitlab": gitlab_ref,
            "ghcr": ghcr_ref,
        },
    }

    images = data.get("images", [])
    replaced = False
    for i, img in enumerate(images):
        if img.get("name") == args.name and img.get("tag") == args.tag:
            images[i] = entry
            replaced = True
            break
    if not replaced:
        images.append(entry)

    data["images"] = images
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"manifest updated: {args.name}:{args.tag} (digest {digest or 'unknown'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
