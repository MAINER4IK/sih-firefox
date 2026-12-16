import { webcrypto as crypto } from 'node:crypto';

const enc = new TextEncoder();

function b64(bytes) {
  return Buffer.from(bytes).toString('base64');
}

const passkey = 'probe123';
const account = {
  shared_secret: 'AAAAAAAAAAAAAAAAAAAAAAAAAAA=',
  serial_number: 1,
  revocations: {},
  uri: 'https://steamcommunity.com/login/home',
  server_time: Math.floor(Date.now() / 1000),
  account_name: 'probe',
  token_gid: 'AAAAAAAAAAAAAAAAAAAAAAAAAAA=',
  identity_secret: 'AAAAAAAAAAAAAAAAAAAAAAAAAAA=',
  secret_1: 'AAAAAAAAAAAAAAAAAAAAAAAAAAA=',
  status: 1,
  device_id: 'android:0000000000000000',
  phone_number_hint: '',
  Session: { SteamID: '76561190000000001', SessionID: 'AAAAAAAAAAAAAAAAAAAAAAAAAAA=', WebCookie: 'probe' }
};

const salt = crypto.getRandomValues(new Uint8Array(8));
const iv = crypto.getRandomValues(new Uint8Array(16));

const baseKey = await crypto.subtle.importKey('raw', enc.encode(passkey), 'PBKDF2', false, ['deriveKey']);
const key = await crypto.subtle.deriveKey(
  { name: 'PBKDF2', salt, iterations: 50000, hash: 'SHA-1' },
  baseKey,
  { name: 'AES-CBC', length: 256 },
  false,
  ['encrypt', 'decrypt']
);
const ciphertext = await crypto.subtle.encrypt({ name: 'AES-CBC', iv }, key, enc.encode(JSON.stringify(account)));

const manifest = {
  encrypted: true,
  first_run: false,
  entries: [
    {
      encryption_salt: b64(salt),
      encryption_iv: b64(iv),
      filename: '76561190000000001.maFile',
      steamid: '76561190000000001',
      settings: {}
    }
  ],
  periodic_checking_interval: 5,
  mobile_background_interval_min: 30
};

console.log(JSON.stringify({
  passkey,
  steamId: '76561190000000001',
  encrypted: b64(new Uint8Array(ciphertext)),
  salt: b64(salt),
  iv: b64(iv),
  manifest: JSON.stringify(manifest)
}, null, 2));
