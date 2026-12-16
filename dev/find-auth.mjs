import fs from 'node:fs';

const dirs = ['firefox-ext/dist/assets', 'firefox-ext/_locales/en'];
const needles = ['Checking authorization', 'authorization', 'checkAuth', 'isAuth'];

for (const dir of dirs) {
  if (!fs.existsSync(dir)) continue;
  for (const name of fs.readdirSync(dir)) {
    const p = dir + '/' + name;
    if (!/\.(js|json)$/.test(name)) continue;
    const t = fs.readFileSync(p, 'utf8');
    for (const n of needles) {
      let i = -1, c = 0;
      while ((i = t.indexOf(n, i + 1)) >= 0 && c < 3) {
        c++;
        console.log('===', p, '|', n, '|', JSON.stringify(t.slice(Math.max(0, i - 260), i + 220)));
      }
    }
  }
}
