import fs from 'node:fs';

const files = [
  'C:/Users/MAINER4IK/Downloads/76561199085012283.maFile',
  'C:/Users/MAINER4IK/Downloads/76561199085012283 (1).maFile',
  'D:/test/Steam Guard/maFiles/76561199085012283.maFile'
];

for (const f of files) {
  try {
    const raw = fs.readFileSync(f, 'utf8');
    let j;
    try { j = JSON.parse(raw); } catch (e) { console.log(f, '| NOT JSON |', raw.slice(0, 120)); continue; }
    const keys = Object.keys(j);
    const sess = j.Session && typeof j.Session === 'object' ? Object.keys(j.Session) : null;
    console.log('---', f);
    console.log('  size:', raw.length, 'bytes');
    console.log('  keys:', keys.join(','));
    console.log('  Session:', sess ? sess.join(',') : '(none)');
    console.log('  SteamID:', j.Session && j.Session.SteamID ? String(j.Session.SteamID) : '(none)');
    console.log('  encrypted fields:', ['encrypted', 'encryption_iv', 'encryption_salt', 'mac'].filter((k) => k in j).join(',') || '(no)');
  } catch (e) {
    console.log(f, '| error:', e.message);
  }
}
