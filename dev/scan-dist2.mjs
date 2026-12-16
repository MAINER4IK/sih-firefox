import fs from 'node:fs';

const files = ['firefox-ext/dist/app.bundle.959af40cb33d8bea8983.js', 'firefox-ext/dist/app.bundle.fb6c04435f294e819b3f.js'];
for (const f of files) {
  const t = fs.readFileSync(f, 'utf8');
  console.log('===', f);
  let i = -1, n = 0;
  while ((i = t.indexOf('sendMessage(', i + 1)) >= 0 && n < 8) {
    n++;
    console.log(' ...', JSON.stringify(t.slice(Math.max(0, i - 160), i + 200)));
  }
}
