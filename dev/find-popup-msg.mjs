import fs from 'node:fs';

const files = [
  'firefox-ext/dist/assets/popup.c4644925.js'
];

for (const f of files) {
  const t = fs.readFileSync(f, 'utf8');
  console.log('===', f, 'len', t.length);
  let i = -1, n = 0;
  while ((i = t.indexOf('sendMessage(', i + 1)) >= 0 && n < 20) {
    n++;
    console.log('---', JSON.stringify(t.slice(Math.max(0, i - 220), i + 260)));
  }
  console.log('count shown', n);
}
