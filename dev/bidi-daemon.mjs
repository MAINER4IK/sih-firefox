// Long-lived WebDriver BiDi daemon: Firefox allows only ONE active session,
// so everything goes through this single connection.
// Commands: append {id, method, params} lines to dev/bidi-cmd.jsonl
// Results:  dev/bidi-out/<id>.json
// Console:  dev/bidi-events.jsonl
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const PORT = process.env.BIDI_PORT || 9333;
const QUIET = process.env.BIDI_QUIET === '1';
let eventCount = 0;
const DIR = process.env.BIDI_DIR || path.dirname(fileURLToPath(import.meta.url));
const CMD = path.join(DIR, 'bidi-cmd.jsonl');
const OUT = path.join(DIR, 'bidi-out');
const EVENTS = path.join(DIR, 'bidi-events.jsonl');

fs.mkdirSync(OUT, { recursive: true });
fs.writeFileSync(CMD, '');
fs.writeFileSync(EVENTS, '');
try { fs.unlinkSync(path.join(DIR, 'bidi-ready')); } catch {}

let nextId = 1000;
const pending = new Map();
let ws;
let offset = 0;

function send(method, params = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

function start() {
  ws = new WebSocket(`ws://127.0.0.1:${PORT}/session`);
  ws.onopen = async () => {
    console.log('connected');
    try {
      await send('session.new', { capabilities: { alwaysMatch: { browserName: 'firefox' } } });
      console.log('session created');
    } catch (e) {
      console.log('session.new: ' + e.message);
    }
    try {
      await send('session.subscribe', { events: ['log.entryAdded'] });
      console.log('subscribed to log.entryAdded');
    } catch (e) {
      console.log('subscribe: ' + e.message);
    }
    fs.writeFileSync(path.join(DIR, 'bidi-ready'), String(Date.now()));
  };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const p = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.type === 'error') p.reject(new Error(`${msg.error}: ${msg.message}`));
      else p.resolve(msg.result);
    } else if (msg.type === 'event' && msg.method === 'log.entryAdded') {
      if (QUIET) return;
      const e = msg.params;
      if (eventCount++ > 1500) return;
      fs.appendFileSync(EVENTS, JSON.stringify(e) + '\n');
    }
  };
  ws.onclose = () => {
    console.log('socket closed');
    process.exit(0);
  };
  ws.onerror = (e) => console.log('ws error: ' + (e.message || ''));
}

start();

setInterval(() => {
  try {
    const data = fs.readFileSync(CMD, 'utf8');
    if (data.length > offset) {
      const chunk = data.slice(offset);
      offset = data.length;
      for (const line of chunk.split('\n')) {
        if (!line.trim()) continue;
        let req;
        try { req = JSON.parse(line); } catch { continue; }
        send(req.method, req.params || {})
          .then((result) => fs.writeFileSync(path.join(OUT, `${req.id}.json`), JSON.stringify({ ok: true, result })))
          .catch((err) => fs.writeFileSync(path.join(OUT, `${req.id}.json`), JSON.stringify({ ok: false, error: err.message })));
      }
    }
  } catch {}
  // keep the session alive
  send('session.status', {}).catch(() => {});
}, 1500);
