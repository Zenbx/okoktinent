const { proxy } = require('./_proxy');

function mediaTarget(req) {
  const incoming = new URL(req.url, 'http://localhost');
  if (incoming.searchParams.has('p')) {
    const suffix = String(incoming.searchParams.get('p') || '').replace(/^\/+|\/+$/g, '');
    incoming.searchParams.delete('p');
    return {
      path: suffix ? `/media/${suffix}` : '/media',
      search: incoming.search,
    };
  }
  const path = incoming.pathname.startsWith('/media') ? incoming.pathname : '/media';
  return { path, search: incoming.search };
}

module.exports = (req, res) => {
  const target = mediaTarget(req);
  proxy(req, res, target.path, target.search);
};
