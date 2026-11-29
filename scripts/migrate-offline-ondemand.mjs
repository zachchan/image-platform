#!/usr/bin/env node
/**
 * Migrate manifest offline blobs: CNB static release URLs -> on-demand descriptor.
 *
 * Old decrypted shape (per image):
 *   {"cnb": {"amd64": "<release url>", "arm64": "<release url>"},
 *    "quark": {"amd64": "<url>", "arm64": "<url>"}}
 * New decrypted shape:
 *   {"cnb": {"ondemand": true, "endpoint": "https://packager.chatgpt.us.kg",
 *             "name": "<manifest camelCase name>", "tag": "<tag>",
 *             "arches": ["amd64", "arm64"]},
 *    "quark": {"amd64": "<url>", "arm64": "<url>"}}   (kept as-is)
 *
 * Crypto matches scripts/encrypt-offline.mjs and site/index.html:
 *   PBKDF2-SHA256, 100000 iterations, 16-byte salt -> AES-GCM-256 key;
 *   AES-GCM, 12-byte IV. Each migrated blob gets a fresh random salt/IV.
 *
 * Usage:
 *   Migrate every entry that still has an old-style blob:
 *     node scripts/migrate-offline-ondemand.mjs --password-file <pw> \
 *       --manifest site/images.json --endpoint https://packager.chatgpt.us.kg [--apply]
 *   Build a fresh blob for one (new) image that has no offline field yet:
 *     ... --new-name <camelName> --new-tag <tag> \
 *       --quark-json '{"amd64":"<url>","arm64":"<url>"}' [--arches amd64,arm64] [--apply]
 *   Without --apply this is a dry run: it only prints planned actions.
 *   It never prints the password or any URL, only image names/tags/arches.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { webcrypto } from 'node:crypto';

const { subtle } = webcrypto;
const enc = new TextEncoder();
const dec = new TextDecoder();
const b64 = (buf) => Buffer.from(buf).toString('base64');
const unb64 = (s) => Uint8Array.from(Buffer.from(s, 'base64'));

function parseArgs() {
  const args = process.argv.slice(2);
  const out = {};
  for (let i = 0; i < args.length; i++) {
    if (!args[i].startsWith('--')) continue;
    const key = args[i].replace(/^--/, '');
    if (key === 'apply') { out.apply = true; continue; }
    out[key] = args[i + 1];
    i++;
  }
  return out;
}

async function deriveKey(password, salt) {
  const keyMaterial = await subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveKey']);
  return subtle.deriveKey(
    { name: 'PBKDF2', salt, iterations: 100000, hash: 'SHA-256' },
    keyMaterial, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
}

async function decryptBlob(blob, password) {
  const key = await deriveKey(password, unb64(blob.salt));
  const plain = await subtle.decrypt(
    { name: 'AES-GCM', iv: unb64(blob.iv) }, key, unb64(blob.data));
  return JSON.parse(dec.decode(plain));
}

async function encryptJson(obj, password) {
  const salt = webcrypto.getRandomValues(new Uint8Array(16));
  const iv = webcrypto.getRandomValues(new Uint8Array(12));
  const key = await deriveKey(password, salt);
  const ciphertext = await subtle.encrypt(
    { name: 'AES-GCM', iv }, key, enc.encode(JSON.stringify(obj)));
  return { salt: b64(salt), iv: b64(iv), data: b64(ciphertext) };
}

const ARCHES = new Set(['amd64', 'arm64']);

async function main() {
  const args = parseArgs();
  const pwFile = args['password-file'];
  const manifestPath = args.manifest;
  const endpoint = args.endpoint;
  if (!pwFile || !manifestPath || !endpoint) {
    console.error('usage: node scripts/migrate-offline-ondemand.mjs --password-file <pw> --manifest <images.json> --endpoint <url> [--apply] [--new-name <n> --new-tag <t> --quark-json \'{...}\' [--arches amd64,arm64]]');
    process.exit(1);
  }
  const password = readFileSync(pwFile, 'utf-8').trim();
  if (!password) { console.error('empty password file'); process.exit(1); }
  const manifest = JSON.parse(readFileSync(manifestPath, 'utf-8'));
  const images = Array.isArray(manifest) ? manifest : manifest.images;
  if (!Array.isArray(images)) { console.error('manifest has no images array'); process.exit(1); }

  let migrated = 0, skipped = 0, noOffline = 0, endpointUpdated = 0, added = 0;
  const skippedList = [];

  // --new-name/--new-tag: fresh blob for one image (new images without offline field).
  if (args['new-name'] || args['new-tag']) {
    const name = args['new-name'];
    const tag = args['new-tag'];
    if (!name || !tag || !args['quark-json']) {
      console.error('--new-name and --new-tag require --quark-json');
      process.exit(1);
    }
    const quark = JSON.parse(args['quark-json']);
    const arches = (args.arches || 'amd64,arm64').split(',').map((s) => s.trim()).filter((a) => ARCHES.has(a));
    const entry = images.find((im) => im.name === name && im.tag === tag);
    if (!entry) { console.error(`no manifest entry for ${name}:${tag}`); process.exit(1); }
    const blob = await encryptJson(
      { cnb: { ondemand: true, endpoint, name, tag, arches }, quark }, password);
    entry.offline = blob;
    added++;
    console.log(`ADD blob for ${name}:${tag} arches=${arches.join(',')}`);
  }

  for (const img of images) {
    const label = `${img.name}:${img.tag}`;
    if (!img.offline) { noOffline++; skippedList.push(label); continue; }
    let old;
    try {
      old = await decryptBlob(img.offline, password);
    } catch (e) {
      console.error(`DECRYPT FAILED for ${label} (wrong password or corrupt blob): ${e.message}`);
      process.exit(1);
    }
    const cnb = old.cnb || {};
    if (cnb.ondemand) {
      if (cnb.endpoint === endpoint) { skipped++; continue; }
      const next = { ...old, cnb: { ...cnb, endpoint } };
      if (args.apply) img.offline = await encryptJson(next, password);
      endpointUpdated++;
      console.log(`UPDATE endpoint for ${label}`);
      continue;
    }
    const arches = Object.keys(cnb).filter((a) => ARCHES.has(a));
    const next = {
      cnb: { ondemand: true, endpoint, name: img.name, tag: img.tag, arches: arches.length ? arches : ['amd64'] },
      quark: old.quark || {},
    };
    if (args.apply) img.offline = await encryptJson(next, password);
    migrated++;
    console.log(`MIGRATE ${label} arches=${next.cnb.arches.join(',')} quark_arches=${Object.keys(next.quark).join(',') || 'none'}`);
  }

  console.log(`summary: migrated=${migrated} added=${added} endpoint_updated=${endpointUpdated} already_ondemand_skipped=${skipped} no_offline_skipped=${noOffline}`);
  if (skippedList.length) console.log(`no offline field (left as-is): ${skippedList.join(', ')}`);
  if (args.apply) {
    writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + '\n');
    console.log(`wrote ${manifestPath}`);
  } else {
    console.log('dry run only (pass --apply to write)');
  }
}

main().catch((e) => { console.error(e); process.exit(1); });
