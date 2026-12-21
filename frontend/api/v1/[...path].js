const { proxy } = require('../_proxy');

module.exports = (req, res) => {
  const parts = req.query.path;
  const suffix = Array.isArray(parts) ? parts.join('/') : parts || '';
  proxy(req, res, `/api/v1/${suffix}`.replace(/\/$/, '') || '/api/v1');
};
