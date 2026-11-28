#!/usr/bin/env node
/**
 * Decrypt an offline blob (verification helper, mirrors site/index.html).
 * Usage:
 *   node scripts/decrypt-offline.mjs --password-file <path> --input <blob.json>
 * Prints the decrypted JSON to stdout. Never prints the password.
 */
import { readFileSync } from 'node:fs';
import { webcrypto } from 'node:crypto';

const { subtle } = webcrypto;

function parseArgs() {
  const args = process.argv.slice(2);
  const out = {};
  for (let i = 0; i < args.length; i += 2) {
    out[args[i].replace(/^--/, '')] = args[i + 1];
  }
  return out;
}
const dec = new TextDecoder();
const unb64 = (s) => Uint8Array.from(Buffer.from(s, 'base64'));

async function main() {
  const { 'password-file': pwFile, input } = parseArgs();
  if (!pwFile || !input) {
    console.error('usage: node scripts/decrypt-offline.mjs --password-file <path> --input <blob.json>');
    process.exit(1);
  }
  const password = readFileSync(pwFile, 'utf-8').trim();
  const blob = JSON.parse(readFileSync(input, 'utf-8'));
  const salt = unb64(blob.salt);
  const iv = unb64(blob.iv);
  const data = unb64(blob.data);
  const keyMaterial = await subtle.importKey('raw', new TextEncoder().encode(password), 'PBKDF2', false, ['deriveKey']);
  const key = await subtle.deriveKey(
    { name: 'PBKDF2', salt, iterations: 100000, hash: 'SHA-256' },
    keyMaterial,
    { name: 'AES-GCM', length: 256 },
    false,
    ['decrypt'],
  );
  const plaintext = await subtle.decrypt({ name: 'AES-GCM', iv }, key, data);
  console.log(dec.decode(plaintext));
}

main().catch((e) => { console.error('decrypt failed:', e.message); process.exit(1); });
