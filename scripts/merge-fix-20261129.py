#!/usr/bin/env python3
"""Merge sizes + enrichment into the image platform manifest/details.

- site/images.json: add per-entry "size": {"amd64": bytes|null, "arm64": bytes|null}
  from sizes.json (measured 2026-11-29 from CNB registry, layers sum).
- site/image-details.json: merge enrichment.json fields
  (service_address, service_note, category, machines, description) into the
  details entry the page actually resolves for each manifest entry
  (name@tag first, fall back to bare name). Creates missing name@tag entries.
- Fix prose size claims that contradict measured sizes (gitlabCe 3.71GB,
  dockerWechat 5.1GB, alpine 5MB, busybox 1MB). Runtime-memory claims
  (aiPanel 3.7GB RAM, aiPanelDesk 164MB RAM) are left alone.
- Does NOT touch offline blobs, pull addresses, Quark data, passwords.
"""
import json
import os
import re

BASE = os.path.expanduser("~/workspace/image-platform")
MANIFEST = os.path.join(BASE, "site/images.json")
DETAILS = os.path.join(BASE, "site/image-details.json")
SIZES = os.path.join(BASE, "sizes.json")
ENRICH = os.path.join(BASE, "enrichment.json")


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def dump(p, obj):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def fix_size_prose(text):
    """Replace prose size claims that contradict measured compressed sizes."""
    if not isinstance(text, str):
        return text
    text = text.replace(
        "镜像约 3.71GB，拉取较慢",
        "镜像压缩包 amd64 约 1.40GB、arm64 约 1.34GB，拉取较慢")
    text = text.replace(
        "（约 3.71GB，NAS 上给了 8G 内存）",
        "（压缩包 amd64 约 1.40GB、arm64 约 1.34GB；NAS 上给了 8G 内存）")
    text = text.replace("镜像约 5.1GB；", "镜像压缩包约 3.24GB；")
    text = text.replace("（约 5.1GB）", "（压缩包约 3.24GB）")
    text = text.replace("极小 Linux 基础镜像（约 5MB），做 Dockerfile 底座。",
                        "极小 Linux 基础镜像，做 Dockerfile 底座。")
    text = text.replace("极小 Linux 基础镜像（约 5MB），适合做精简运行环境与 Dockerfile 底座。",
                        "极小 Linux 基础镜像，适合做精简运行环境与 Dockerfile 底座。")
    text = text.replace("极小工具集（约 1MB），集成常用 Unix 工具。",
                        "极小工具集，集成常用 Unix 工具。")
    text = text.replace("极小工具集镜像（约 1MB），集成常用 Unix 工具，适合调试与一次性任务。",
                        "极小工具集镜像，集成常用 Unix 工具，适合调试与一次性任务。")
    return text


def main():
    manifest = load(MANIFEST)
    details = load(DETAILS)
    sizes = {(s["name"], s["tag"]): s["size"]
             for s in load(SIZES)["sizes"]}
    enrich = load(ENRICH)["entries"]

    images = manifest["images"]
    assert len(images) == 64, len(images)
    assert len(sizes) == 64, len(sizes)

    # --- 1. sizes into manifest (insert "size" after "updated_at") ---
    missing_size = []
    for img in images:
        key = (img["name"], img["tag"])
        if key not in sizes:
            missing_size.append(key)
            continue
        new_entry = {}
        for k, v in img.items():
            new_entry[k] = v
            if k == "updated_at":
                new_entry["size"] = sizes[key]
        if "updated_at" not in img:
            new_entry["size"] = sizes[key]
        img.clear()
        img.update(new_entry)
    assert not missing_size, missing_size

    # --- 2. enrichment into details, resolved the way the page resolves ---
    # enrichment keying: bare name for the first-sorted tag of that name,
    # else name@tag. details keying: name@tag if present, else bare name.
    first_tag = {}
    for img in images:
        n, t = img["name"], img["tag"]
        if n not in first_tag or t < first_tag[n]:
            first_tag[n] = t

    def enrich_key(name, tag):
        return name if first_tag[name] == tag else f"{name}@{tag}"

    final_keys = set(details.keys()) | set(enrich.keys())

    def details_key(name, tag):
        cand = f"{name}@{tag}"
        return cand if cand in final_keys else name

    def arch_str(size):
        a = bool(size.get("amd64"))
        r = bool(size.get("arm64"))
        if a and r:
            return "amd64 / arm64"
        if a:
            return "amd64"
        if r:
            return "arm64"
        return ""

    merged = 0
    created = []
    for img in images:
        name, tag = img["name"], img["tag"]
        ek = enrich_key(name, tag)
        e = enrich.get(ek)
        assert e is not None, f"no enrichment for {ek}"
        dk = details_key(name, tag)
        desc = fix_size_prose(e["description"])
        if dk in details:
            d = details[dk]
            d["purpose"] = fix_size_prose(d.get("purpose", ""))
            d["notes"] = fix_size_prose(d.get("notes", ""))
        else:
            d = {
                "arch": arch_str(sizes[(name, tag)]),
                "purpose": desc,
                "notes": fix_size_prose(e.get("service_note") or ""),
                "usage": [{"code": "docker pull {ref}", "label": "docker pull"}],
            }
            details[dk] = d
            created.append(dk)
        d["service_address"] = e.get("service_address")
        d["service_note"] = e.get("service_note")
        d["category"] = e.get("category")
        d["machines"] = e.get("machines", [])
        d["description"] = desc
        merged += 1

    # Fix prose in details entries not covered by any manifest entry.
    for k, d in details.items():
        d["purpose"] = fix_size_prose(d.get("purpose", ""))
        d["notes"] = fix_size_prose(d.get("notes", ""))

    dump(MANIFEST, manifest)
    dump(DETAILS, details)
    print(f"manifest: 64 entries sized; details: {merged} merged, "
          f"{len(created)} created: {sorted(created)}")
    print(f"details keys now: {len(details)}")


if __name__ == "__main__":
    main()
