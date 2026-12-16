// Probe the SIH backend /get/token endpoint with different Origin headers,
// using the sih.login cookie of the test profile.
const COOKIE = process.env.SIH_COOKIE || '';
const CHROME_ID = 'cmeakgjggjdlcpncigglobpjbkabhmjl';
const UUID = '235951e4-4c22-4925-b7be-d0599b10da6e';

const cases = [
  ['no-origin-no-cookie', '', {}],
  ['cookie-only', COOKIE, {}],
  ['cookie+chrome-origin', COOKIE, { origin: `chrome-extension://${CHROME_ID}` }],
  ['cookie+moz-origin', COOKIE, { origin: `moz-extension://${UUID}` }],
  ['cookie+web-origin', COOKIE, { origin: 'https://core.sih.app' }],
];

for (const [name, cookie, extra] of cases) {
  const headers = {};
  if (cookie) headers.cookie = `sih.login=${cookie}`;
  for (const [k, v] of Object.entries(extra)) headers[k] = v;
  try {
    const res = await fetch('https://core.sih.app/get/token', { headers, redirect: 'manual' });
    const text = (await res.text()).slice(0, 160);
    console.log(`${name}: ${res.status} ${text}`);
  } catch (e) {
    console.log(`${name}: ERROR ${e.message}`);
  }
}
