'use strict';

const crypto = require('node:crypto');

// Only substitute bundled resources and the preview-close handler. Keep every
// BioDesk control, event target and application script in its original order.
function renderPage(source, cspSource, asset, bridge) {
  const nonce = crypto.randomBytes(20).toString('hex');
  const policy = [
    "default-src 'none'", "base-uri 'none'", "form-action 'none'",
    "script-src 'nonce-" + nonce + "'", "style-src " + cspSource + " 'unsafe-inline'",
    "img-src " + cspSource + " data: blob:", "worker-src blob:",
    "font-src " + cspSource + " data:", // Limit direct downloads to public Mol* data providers. Model requests
    // still go through the authenticated extension bridge.
    "connect-src blob: data: https://molstarvolseg.ncbr.muni.cz/v2/ https://www.ebi.ac.uk/emdb/ https://www.ebi.ac.uk/pdbe/ https://ftp.ebi.ac.uk/pub/databases/emdb/ https://files.rcsb.org https://models.rcsb.org https://maps.rcsb.org https://alphafold.ebi.ac.uk"
  ].join('; ');
  const attr = value => String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;');
  const monitor = '<script nonce="' + nonce + '" src="' + attr(bridge) + '"></script>';
  let scripts = 0;
  const page = source
    .replace(/<meta charset="utf-8">/i, match =>
      match + '<meta http-equiv="Content-Security-Policy" content="' + attr(policy) + '">' +
      '<style>html,body{padding:0}body{color-scheme:dark}button,input,select,textarea{font-family:inherit}</style>')
    .replace(/<script src="([\w.-]+\.js)"><\/script>/g, (_, name) =>
      (scripts++ === 0 ? monitor : '') +
      '<script nonce="' + nonce + '" src="' + attr(asset(name)) + '"></script>')
    .replace(/href="([\w.-]+\.css)"/g, (_, name) => 'href="' + attr(asset(name)) + '"')
    .replace('onclick="this.closest(\'dialog\').close()"', 'data-biodesk-close-preview');
  if (!scripts || !page.includes('Content-Security-Policy') || /<script(?! nonce=)|\son\w+=["']/i.test(page)) {
    throw new Error('当前 BioDesk 页面有未处理的脚本。请使用与网页配套的插件。');
  }
  return page;
}

module.exports = { renderPage };
