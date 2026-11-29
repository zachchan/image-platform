#!/usr/bin/env python3
"""Update site/images.json manifest after a sync/build run.

Usage:
  python3 scripts/update-manifest.py --name frpc --tag 0.69.1 \
      --source snowdreamtech/frpc:0.69.1 --ok cnb,ghcr

Reads the current manifest (if any), adds/updates the entry for the
given image+tag. Only registries listed in --ok get a pull address, so a
failed push never shows up as an available address. The digest is taken
from the manifest list (via skopeo inspect --raw, hashed); if no digest
can be determined the run fails instead of overwriting a good value
with an empty one.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

MANIFEST = "site/images.json"

# Display-name normalization: the manifest `name` field uses camelCase for
# the multi-word images, matching the offline-package release tags
# (e.g. immichServer-v3.4.1). The upstream registry names stay hyphenated,
# and the registry repo names in our three registries must stay lowercase
# hyphenated (Docker repository names cannot contain uppercase), so the
# pull addresses are built from the hyphenated form, never from the
# camelCase display name.
NAME_NORMALIZE = {
    "immich-server": "immichServer",
    "immich-machine-learning": "immichMachineLearning",
    "immich-postgres": "immichPostgres",
    "portainer-ce": "portainerCe",
    "gitlab-ce": "gitlabCe",
    "cf-prober": "cfProber",
    "frp-panel": "frpPanel",
    "cfsm-agent": "cfsmAgent",
    # 2026-11-29 batch (33 new entries): upstream hyphenated -> camelCase.
    "intranet-monitor": "intranetMonitor",
    "workbuddy2api-hub": "workbuddy2apiHub",
    "ai-panel": "aiPanel",
    "ai-panel-desk": "aiPanelDesk",
    "npu-load-gen": "npuLoadGen",
    "homeline-gw": "homelineGw",
    "mattermost-team": "mattermostTeam",
    "exam-app": "examApp",
    "dify-api": "difyApi",
    "dify-web": "difyWeb",
    "dify-agent-backend": "difyAgentBackend",
    "dify-agent-local-sandbox": "difyAgentLocalSandbox",
    "dify-sandbox": "difySandbox",
    "dify-plugin-daemon": "difyPluginDaemon",
    "text-embeddings-inference": "textEmbeddingsInference",
    "docker-wechat-sogou-pinyin": "dockerWechatSogouPinyin",
    "minio-local": "minioLocal",
    # 2026-11-29 batch (Dubai/HK 3 new): upstream hyphenated -> camelCase.
    "rustdesk-server": "rustdeskServer",
    "backend-app": "backendApp",
}
# Reverse map: camelCase display name -> lowercase hyphenated registry name.
REGISTRY_NAME = {v: k for k, v in NAME_NORMALIZE.items()}

REGISTRY_REFS = {
    "cnb": "docker.cnb.cool/bin_404/image-platform/{name}:{tag}",
    "gitlab": "146.235.207.70:55592/root/image-platform/{name}:{tag}",
    "ghcr": "ghcr.io/zachchan/image-platform/{name}:{tag}",
}


def skopeo_digest(ref):
    """Digest of the manifest list at ref, via --raw + sha256."""
    try:
        out = subprocess.run(
            ["skopeo", "inspect", "--raw", f"docker://{ref}"],
            capture_output=True, timeout=120, check=True,
        )
        return "sha256:" + hashlib.sha256(out.stdout).hexdigest()
    except subprocess.CalledProcessError as e:
        sys.stderr.write(f"skopeo inspect failed for {ref}: {e.stderr.decode(errors='replace')}\n")
        return ""
    except Exception as e:
        sys.stderr.write(f"skopeo inspect failed for {ref}: {e}\n")
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--ok", default="cnb,ghcr,gitlab",
                    help="comma-separated registries whose push succeeded")
    args = ap.parse_args()

    ok = [r.strip() for r in args.ok.split(",") if r.strip()]
    ok = [r for r in ok if r in REGISTRY_REFS]
    if not ok:
        sys.stderr.write("no successful registry in --ok, refusing to update manifest\n")
        return 1

    # Normalize the display name to camelCase (a re-sync passing the
    # hyphenated upstream name must not revive a duplicate hyphenated
    # entry next to the renamed one).
    args.name = NAME_NORMALIZE.get(args.name, args.name)
    # Registry repo names stay lowercase hyphenated.
    registry_name = REGISTRY_NAME.get(args.name, args.name)

    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {"updated_at": "", "images": []}

    pull = {
        r: REGISTRY_REFS[r].format(name=registry_name, tag=args.tag) for r in ok
    }

    digest = ""
    for r in ok:
        digest = skopeo_digest(pull[r])
        if digest:
            break
    if not digest:
        sys.stderr.write(
            f"could not determine digest for {args.name}:{args.tag} "
            f"from any of {ok}; refusing to overwrite manifest\n"
        )
        return 1

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entry = {
        "name": args.name,
        "tag": args.tag,
        "source": args.source,
        "digest": digest,
        "updated_at": now,
        "pull": pull,
    }

    images = data.get("images", [])
    replaced = False
    for i, img in enumerate(images):
        if img.get("name") == args.name and img.get("tag") == args.tag:
            # Same digest and same pull addresses as before: keep the old
            # entry (and its time) so a no-op re-run produces no commit
            # and no redeploy.
            if img.get("digest") == digest and img.get("pull") == pull:
                print(f"manifest unchanged: {args.name}:{args.tag} (digest {digest})")
                return 0
            # Preserve the offline-package blob: a re-sync must not wipe
            # the encrypted offline URLs (they are not recomputed here).
            if img.get("offline"):
                entry["offline"] = img["offline"]
            # Preserve the measured image size (sizes.json, 2026-11-29):
            # same rule as offline — re-sync must not wipe it.
            if img.get("size"):
                entry["size"] = img["size"]
            images[i] = entry
            replaced = True
            break
    if not replaced:
        images.append(entry)

    images.sort(key=lambda x: (x.get("name", ""), x.get("tag", "")))
    data["images"] = images
    data["updated_at"] = now

    # Atomic write: temp file in the same dir, then replace.
    out_dir = os.path.dirname(MANIFEST) or "."
    fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".images.json.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, MANIFEST)
    except Exception:
        os.unlink(tmp)
        raise

    print(f"manifest updated: {args.name}:{args.tag} (digest {digest})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
