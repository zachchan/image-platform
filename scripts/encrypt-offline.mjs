#!/usr/bin/env node
/**
 * Encrypt offline package URLs for site/images.json.
 *
 * Scheme (must match the page's Web Crypto decryption in site/index.html):
 *   - PBKDF2-SHA256, 100000 iterations, random 16-byte salt -> 256-bit key
 *   - AES-GCM-256, random 12-byte IV, ciphertext || 16-byte auth tag
 *   - Output JSON: { salt: base64, iv: base64, data: base64 }
 *
 * Usage:
 *   node scripts/encrypt-offline.mjs --password-file <path> --input <urls.json> --output <blob.json>
 *   urls.json: {"cnb": "https://...", "quark": "https://..."}
 *   blob.json: {"salt": "...", "iv": "...", "data": "..."}  (paste into images.json "offline" field)
 *
 * The password file contains only the password (no trailing newline matters;
 * it is trimmed). Never print the password.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { webcrypto } from 'node:crypto';

const { subtle } = webcrypto;

function parseArgs() {
  const args = process.argv.slice(2);
  const out = {};
  for (let i = 0; i < args.length; i += 2) {
    const key = args[i].replace(/^--/, '');
    out[key] = args[i + 1];
  }
  return out;
}

const b64 = (buf) => Buffer.from(buf).toString('base64');
const enc = new TextEncoder();

async function main() {
  const { 'password-file': pwFile, input, output } = parseArgs();
  if (!pwFile || !input || !output) {
    console.error('usage: node scripts/encrypt-offline.mjs --password-file <path> --input <urls.json> --output <blob.json>');
    process.exit(1);
  }
  const password = readFileSync(pwFile, 'utf-8').trim();
  if (!password) {
    console.error('empty password file');
    process.exit(1);
  }
  const urls = JSON.parse(readFileSync(input, 'utf-8'));
  const plaintext = enc.encode(JSON.stringify(urls));

  const salt = webcrypto.getRandomValues(new Uint8Array(16));
  const iv = webcrypto.getRandomValues(new Uint8Array(12));

  const keyMaterial = await subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveKey']);
  const key = await subtle.deriveKey(
    { name: 'PBKDF2', salt, iterations: 100000, hash: 'SHA-256' },
    keyMaterial,
    { name: 'AES-GCM', length: 256 },
    false,
    ['encrypt', 'decrypt'],
  );
  const ciphertext = await subtle.encrypt({ name: 'AES-GCM', iv }, key, plaintext);

  const blob = { salt: b64(salt), iv: b64(iv), data: b64(ciphertext) };
  writeFileSync(output, JSON.stringify(blob, null, 2) + '\n');
  console.log(`encrypted -> ${output}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
