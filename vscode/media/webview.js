(() => {
  'use strict';
  const vscode = acquireVsCodeApi();
  Object.defineProperty(window, 'bioDeskEditor', {value: true});
  const pending = new Map();
  let serial = 0;

  function call(kind, payload) {
    return new Promise((resolve, reject) => {
      const id = ++serial;
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error('等待 BioDesk 扩展响应超时。'));
      }, kind === 'save' ? 900000 : 190000);
      pending.set(id, { resolve, reject, timer });
      vscode.postMessage({ kind, id, ...payload });
    });
  }

  function warn(error) {
    vscode.postMessage({ kind: 'notice', text: String(error.message || error).slice(0, 300) });
  }

  const nativeFetch = window.fetch.bind(window);
  window.fetch = async (url, opts = {}) => {
    if (typeof url === 'string' && url.startsWith('/') && opts.method === 'POST') {
      const response = await call('post', { route: url, body: opts.body });
      return new Response(response.bytes, {
        status: response.status, headers: { 'Content-Type': response.mime }
      });
    }
    return nativeFetch(url, opts);
  };

  // Use the editor's Save dialog. Some exports are triggered on detached links.
  const isDownload = a => a && a.hasAttribute('download') && /^(blob:|data:)/.test(a.href);
  async function save(anchor) {
    try {
      const name = anchor.download;
      const bytes = await (await nativeFetch(anchor.href)).arrayBuffer();
      await call('save', { name, bytes });
    } catch (error) { warn(error); }
  }
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (isDownload(this)) { void save(this); return; }
    return click.call(this);
  };
  document.addEventListener('click', event => {
    const a = event.target.closest('a');
    if (isDownload(a)) {
      event.preventDefault();
      void save(a);
    }
  }, true);

  function receiveFiles({ input, files }) {
    const target = document.getElementById(input);
    if (!target || !files.length) return;
    if (input === 'attachments' && !window.bioFlow?.enabled) {
      document.getElementById('flowMode').click();
    }
    const transfer = new DataTransfer();
    for (const { bytes, name } of files) transfer.items.add(new File([bytes], name));
    target.files = transfer.files;
    target.dispatchEvent(new Event('change', { bubbles: true }));
  }

  window.addEventListener('message', ({ data }) => {
    if (!data || typeof data !== 'object') return;
    try {
      if (data.kind === 'reply') {
        const request = pending.get(data.id);
        if (!request) return;
        clearTimeout(request.timer);
        pending.delete(data.id);
        if (data.error) request.reject(new Error(data.error));
        else request.resolve(data.result);
      } else if (data.kind === 'files') {
        receiveFiles(data);
      } else if (data.kind === 'activate') {
        const el = document.getElementById(data.target);
        if (!el) return warn('当前版本找不到此入口。');
        const modal = document.querySelector('dialog[open]');
        if (modal && !modal.contains(el)) {
          return warn('请先关闭当前对话框，以免丢失正在填写的内容。');
        }
        if (el.disabled) return warn('请等待当前操作结束或先选择所需数据。');
        if (data.target === 'pv-native') el.dispatchEvent(new Event('biodesk-volseg'));
        else el.click();
      }
    } catch (error) { warn(error); }
  });

  document.querySelector('[data-biodesk-close-preview]')?.addEventListener('click', event => {
    event.currentTarget.closest('dialog').close();
  });
  document.addEventListener('DOMContentLoaded', async () => {
    if (window.deskLink) await window.deskLink.ready;
    const ok = Boolean(window.bioFlow && window.mdStudio && window.links && window.bioGeometry);
    vscode.postMessage({ kind: 'ready', ok });
  }, { once: true });
})();
