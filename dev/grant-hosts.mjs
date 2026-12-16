import fs from 'node:fs';

const p = process.argv[2];
if (!p) {
  console.error('usage: node grant-hosts.mjs <path-to-extensions.json>');
  process.exit(1);
}

const raw = fs.readFileSync(p, 'utf8');
const data = JSON.parse(raw);
const addon = (data.addons || []).find((a) => a.id === 'sih@steaminventoryhelper.firefox');
if (!addon) {
  console.error('addon not found');
  process.exit(1);
}

const wanted = (addon.requestedPermissions && addon.requestedPermissions.origins) || [];
const current = (addon.userPermissions && addon.userPermissions.origins) || [];
console.log('before: origins =', current.length, ' requested =', wanted.length);

if (!addon.userPermissions) addon.userPermissions = { permissions: [], origins: [], data_collection: [] };
addon.userPermissions.origins = Array.from(new Set([...current, ...wanted, '<all_urls>']));

fs.writeFileSync(p, JSON.stringify(data), 'utf8');
console.log('after: origins =', addon.userPermissions.origins.length);
