import fs from 'node:fs';

const t = fs.readFileSync('firefox-ext/bundle/js/background.js', 'utf8');
for (const k of ['PBKDF2_ITERATIONS', 'KEY_SIZE_BYTES', 'SALT_LENGTH', 'IV_LENGTH']) {
  let i = t.indexOf(k);
  let n = 0;
  while (i >= 0 && n < 3) {
    n++;
    console.log(k, '|', JSON.stringify(t.slice(Math.max(0, i - 120), i + 120)));
    i = t.indexOf(k, i + 1);
  }
}
