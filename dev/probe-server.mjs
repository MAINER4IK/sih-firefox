import http from 'node:http';
import fs from 'node:fs';

const OUT = 'probe.jsonl';
fs.writeFileSync(OUT, '');

const server = http.createServer((req, res) => {
  let body = '';
  req.on('data', (c) => { body += c; });
  req.on('end', () => {
    if (req.method === 'POST') {
      fs.appendFileSync(OUT, body + '\n');
    }
    res.writeHead(200, {
      'content-type': 'text/plain',
      'access-control-allow-origin': '*',
      'access-control-allow-headers': '*',
      'access-control-allow-methods': 'POST, OPTIONS'
    });
    res.end('ok');
  });
});

server.listen(8765, '127.0.0.1', () => console.log('probe collector on http://127.0.0.1:8765'));
setTimeout(() => { server.close(); }, 120000);
