const https = require('node:https');
const { URL } = require('node:url');

const TARGET = process.env.API_ORIGIN || 'https://13.61.200.36';
const HOP_BY_HOP = new Set([
  'connection',
  'keep-alive',
  'proxy-authenticate',
  'proxy-authorization',
  'te',
  'trailers',
  'transfer-encoding',
  'upgrade',
  'host',
  'content-length',
]);

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', (chunk) => chunks.push(chunk));
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

function proxy(req, res, targetPath) {
  const incoming = new URL(req.url, 'http://localhost');
  const dest = new URL(targetPath + incoming.search, TARGET);

  const headers = {};
  for (const [key, value] of Object.entries(req.headers)) {
    if (!value || HOP_BY_HOP.has(key.toLowerCase())) continue;
    headers[key] = value;
  }
  headers.host = dest.host;

  const send = (body) => {
    const upstream = https.request(
      dest,
      {
        method: req.method,
        headers,
        rejectUnauthorized: false,
      },
      (up) => {
        res.statusCode = up.statusCode || 502;
        for (const [key, value] of Object.entries(up.headers)) {
          if (!value || HOP_BY_HOP.has(key.toLowerCase())) continue;
          res.setHeader(key, value);
        }
        up.pipe(res);
      },
    );
    upstream.on('error', () => {
      res.statusCode = 502;
      res.setHeader('Content-Type', 'application/json; charset=utf-8');
      res.end(JSON.stringify({ detail: 'API indisponible.' }));
    });
    if (body && body.length) upstream.write(body);
    upstream.end();
  };

  if (req.method === 'GET' || req.method === 'HEAD' || req.method === 'OPTIONS') {
    send();
    return;
  }

  readBody(req).then(send).catch(() => {
    res.statusCode = 400;
    res.end();
  });
}

module.exports = { proxy };
