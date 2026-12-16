import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/dist/assets/popup.c4644925.js', 'utf8');
let i = -1, n = 0;
while ((i = t.indexOf('import_failed', i + 1)) >= 0 && n < 10) {
  n++;
  const near = t.slice(Math.max(0, i - 60), i + 20);
  if (near.includes('normalize')) continue; // i18n table
  console.log('=== usage', n, 'idx', i);
  console.log(t.slice(Math.max(0, i - 2600), i + 400));
}
