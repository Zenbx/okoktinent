const { proxy } = require('./_proxy');

function apiTarget(req) {
  const incoming = new URL(req.url, 'http://localhost');
  if (incoming.searchParams.has('p')) {
    const suffix = String(incoming.searchParams.get('p') || '').replace(/^\/+|\/+$/g, '');
    incoming.searchParams.delete('p');
    return {
      path: suffix ? `/api/v1/${suffix}` : '/api/v1',
      search: incoming.search,
    };
  }
  const path = incoming.pathname.startsWith('/api/v1') ? incoming.pathname : '/api/v1';
  return { path, search: incoming.search };
}

module.exports = (req, res) => {
  const target = apiTarget(req);
  proxy(req, res, target.path, target.search);
};
