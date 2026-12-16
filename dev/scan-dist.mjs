import fs from 'node:fs';
import path from 'node:path';

const dir = 'firefox-ext/dist';
for (const name of fs.readdirSync(dir)) {
  if (!name.endsWith('.js')) continue;
  const t = fs.readFileSync(path.join(dir, name), 'utf8');
  if (!t.includes('sendMessage(') && !t.includes('runtime.connect(')) continue;
  const wrapped = t.includes('__sihFxMessagingPatched');
  // look for sendMessage(<first arg>) where first arg is not an object literal
  const idish = /sendMessage\(\s*(?:[A-Za-z_$][\w$]*|chrome\.runtime\.id)\s*,/.test(t) ||
    /connect\(\s*(?:[A-Za-z_$][\w$]*|chrome\.runtime\.id)\s*,/.test(t);
  console.log(name, '| wrapped:', wrapped, '| id-ish call:', idish, '| size:', t.length);
}
