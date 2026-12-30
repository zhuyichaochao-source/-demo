'use strict';

const vscode = require('vscode');
const path = require('node:path');
const fs = require('node:fs');
const { Service } = require('./service');
const { renderPage } = require('./page');
const manifest = require('../package.json');

const TARGETS = {
  software: 'launch', simulation: 'mdOpen', geometry: 'geometryOpen',
  desktopApps: 'desktopApps', volseg: 'pv-native', examples: 'sampleEntry', commands: 'help',
  history: 'historyBtn', tasks: 'tasks', exportPng: 'save'
};
const win = vscode.window;
let service;
let active;
let output;

function commandsView() {
  return {
    getChildren(parent) { return parent ? [] : manifest.contributes.commands; },
    getTreeItem(cmd) {
      const item = new vscode.TreeItem(cmd.title);
      item.command = { command: cmd.command, title: cmd.title };
      item.iconPath = new vscode.ThemeIcon(cmd.icon.slice(2, -1));
      return item;
    }
  };
}

async function exportFile(message) {
  if (!(message.bytes instanceof ArrayBuffer) || message.bytes.byteLength > 128 * 1024 * 1024) {
    throw new Error('没有可保存的数据，或文件过大。');
  }
  const name = String(message.name || 'BioDesk').replace(/[\/\\:*?"<>|\x00-\x1f]/g, '_')
    .replace(/^\.+/, '').slice(0, 160) || 'BioDesk';
  const base = vscode.workspace.workspaceFolders?.[0]?.uri;
  const uri = await win.showSaveDialog({
    title: '保存 BioDesk 导出文件', saveLabel: '保存',
    defaultUri: base ? vscode.Uri.joinPath(base, name) : vscode.Uri.file(path.join(require('node:os').homedir(), name))
  });
  if (!uri) return false;
  await vscode.workspace.fs.writeFile(uri, new Uint8Array(message.bytes));
  win.setStatusBarMessage('BioDesk · 已保存 ' + path.basename(uri.fsPath), 4000);
  return true;
}

async function respond(panel, msg) {
  const reply = { kind: 'reply', id: msg.id };
  try {
    if (msg.kind === 'post') reply.result = await service.post(msg.route, msg.body);
    else if (msg.kind === 'save') reply.result = await exportFile(msg);
    else return;
  } catch (error) { reply.error = error.message; }
  if (active?.panel === panel) await panel.webview.postMessage(reply);
}

function newPanel(context) {
  const local = (...parts) => vscode.Uri.joinPath(context.extensionUri, ...parts);
  const panel = win.createWebviewPanel('biodesk.workbench', 'BioDesk · 分子工作台',
    vscode.ViewColumn.Active, {
      enableScripts: true, retainContextWhenHidden: true, enableFindWidget: true,
      localResourceRoots: [local('runtime'), local('media')]
    });
  panel.iconPath = local('media', 'icon.png');
  const state = { panel };
  const uri = (...parts) => panel.webview.asWebviewUri(local(...parts)).toString();
  state.ready = new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      reject(new Error('工作台加载超时。请检查 Webview 资源和 WebGL 支持。'));
    }, 60000);
    const receiver = panel.webview.onDidReceiveMessage(message => {
      if (!message || typeof message !== 'object') return;
      if (message.kind === 'ready') {
        clearTimeout(timer);
        if (message.ok) resolve(panel);
        else reject(new Error('三维工作台没有完成初始化，请检查 WebGL 和扩展资源。'));
      } else if (message.kind === 'notice') {
        win.showWarningMessage('BioDesk · ' + String(message.text).slice(0, 300));
      } else if (Number.isSafeInteger(message.id)) {
        respond(panel, message).catch(e => output.appendLine(e.message));
      }
    });
    panel.onDidDispose(() => {
      receiver.dispose();
      clearTimeout(timer);
      if (active === state) active = undefined;
      resolve(undefined);
    });
    const html = fs.readFileSync(path.join(context.extensionPath, 'runtime', 'index.html'), 'utf8');
    panel.webview.html = renderPage(html, panel.webview.cspSource, file => uri('runtime', file),
      uri('media', 'webview.js'));
  });
  state.ready.catch(() => { if (active === state) panel.dispose(); });
  return state;
}

async function showPanel(context) {
  await service.connect();
  if (!active) active = newPanel(context);
  else active.panel.reveal(active.panel.viewColumn);
  return active.ready;
}

async function pickFiles(resource, selected, attach) {
  let uris = resource instanceof vscode.Uri ?
    (Array.isArray(selected) && selected.length ? selected : [resource]) : undefined;
  if (!uris) uris = await win.showOpenDialog({
    title: attach ? '添加到 BioDesk 科研工作流' : '用 BioDesk 打开',
    canSelectFiles: true, canSelectFolders: false, canSelectMany: true,
    openLabel: attach ? '添加数据' : '在 BioDesk 打开'
  });
  if (!uris?.length) return [];
  if (uris.length > (attach ? 8 : 40)) throw new Error(attach ? '每次最多添加 8 个附件。' : '每次最多选择 40 个文件。');
  let total = 0;
  const files = [];
  for (const uri of uris) {
    if (!(uri instanceof vscode.Uri) || !['file', 'vscode-remote'].includes(uri.scheme)) {
      throw new Error('请在本机或远程工作区选择文件。');
    }
    const stat = await vscode.workspace.fs.stat(uri);
    const max = attach ? 3000000 : 32000000;
    if (!(stat.type & vscode.FileType.File) || stat.size > max || (total += stat.size) > 96000000) {
      throw new Error('请检查文件类型和大小。单份附件上限 3 MB，轨迹上限 32 MB。');
    }
    const content = await vscode.workspace.fs.readFile(uri);
    files.push({ name: path.basename(uri.fsPath), bytes: content.buffer.slice(content.byteOffset, content.byteOffset + content.byteLength) });
  }
  return files;
}

async function run(context, command, resource, selected) {
  if (!vscode.workspace.isTrusted) throw new Error('请先在受信任的工作区使用 BioDesk。');
  if (command === 'openBrowser') {
    const { info } = await service.connect();
    if (!/^[\w-]{43}$/.test(info.key)) throw new Error('请检查 BioDesk 服务版本。');
    const url = vscode.Uri.parse('http://127.0.0.1:' + info.port + '/#workspace=' + info.key);
    if (!await vscode.env.openExternal(url)) throw new Error('无法启动浏览器。');
    return;
  }
  if (command === 'diagnostics') {
    const { info } = await service.connect();
    const response = await service.post('/tool', '{"tool":"status"}');
    if (response.status !== 200) throw new Error('工作台未通过接口自检。');
    const status = JSON.parse(Buffer.from(response.bytes).toString('utf8'));
    output.appendLine('BioDesk ' + manifest.version + ' · Python ' + info.python);
    for (const [name, ok] of Object.entries(status.tools)) {
      const label = name === 'PyMOL' ? 'PyMOL 后台渲染 (pymol2)' : name;
      output.appendLine(label + (ok ? ' · 已检测到' : ' · 未检测到'));
    }
    output.appendLine('PyMOL 桌面 ' + (status.pymolDesktop ? '已检测到' : '未检测到') +
      ' · VMD 桌面 ' + (status.vmdDesktop ? '已检测到' : '未检测到') +
      ' · BLAST 数据库 ' + (status.db ? '已检测到' : '未检测到'));
    output.show(true);
    return;
  }
  const attach = command === 'attach';
  let action;
  if (command === 'openFile' || attach) {
    const files = await pickFiles(resource, selected, attach);
    if (!files.length) return;
    action = { kind: 'files', files, input: attach ? 'attachments' : 'file' };
  } else if (TARGETS[command]) {
    action = { kind: 'activate', target: TARGETS[command] };
  }
  const panel = await showPanel(context);
  if (panel && action && !await panel.webview.postMessage(action)) {
    throw new Error('页面尚未就绪，请重试。');
  }
}

function activate(context) {
  output = win.createOutputChannel('BioDesk');
  const storage = context.storageUri || context.globalStorageUri;
  service = new Service(context.extensionPath, storage.fsPath,
    () => vscode.workspace.getConfiguration('biodesk').get('pythonPath', '').trim(),
    line => output.appendLine(line));
  context.subscriptions.push(
    output,
    win.registerTreeDataProvider('biodesk.actions', commandsView()),
    { dispose() { active?.panel.dispose(); } }
  );
  for (const { command } of manifest.contributes.commands) {
    const key = command.split('.')[1];
    context.subscriptions.push(vscode.commands.registerCommand(command, async (...args) => {
      try { await run(context, key, ...args); }
      catch (error) {
        output.appendLine(error.message);
        const choice = await win.showErrorMessage('BioDesk · ' + error.message, '查看日志', '设置 Python');
        if (choice === '查看日志') output.show();
        if (choice === '设置 Python') await vscode.commands.executeCommand('workbench.action.openSettings', 'biodesk.pythonPath');
      }
    }));
  }
}

async function deactivate() {
  await service?.stop();
}

module.exports = { activate, deactivate };
