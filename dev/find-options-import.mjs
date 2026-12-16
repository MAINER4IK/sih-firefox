import fs from 'node:fs';
import path from 'node:path';

const dir = 'firefox-ext/dist';
for (const name of fs.readdirSync(dir)) {
  if (!name.endsWith('.js')) continue;
  const p = path.join(dir, name);
  const t = fs.readFileSync(p, 'utf8');
  for (const pat of ['BACKGROUND_SDA_MULTI_IMPORT_ACCOUNTS', 'ImportAccount', 'sda.modals.import']) {
    const i = t.indexOf(pat);
    if (i >= 0) {
      console.log(p, '|', pat, '| wrapped:', t.includes('__sihFxMessagingPatched'));
      console.log('   ...', JSON.stringify(t.slice(Math.max(0, i - 500), i + 200)));
      break;
    }
  }
}
