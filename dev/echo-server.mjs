import http from 'node:http';

const server = http.createServer((req, res) => {
  res.writeHead(200, {
    'content-type': 'application/json',
    'access-control-allow-origin': '*',
    'access-control-allow-headers': '*',
  });
  res.end(JSON.stringify({ url: req.url, headers: req.headers }));
});

server.listen(8799, '127.0.0.1', () => console.log('echo on http://127.0.0.1:8799'));
