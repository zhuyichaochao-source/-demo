"""Optional browser test using Chromium and Python's websocket-client.

    CHROME_BIN=/path/to/chrome-headless-shell python3 -B tests/browser_smoke.py

The disposable browser profile is created beneath BIO_TEST_CACHE or work/.
Only a loopback HTTP server and the built-in sample are used. The model
adapter is replaced locally to exercise real dispatch without any API key.
"""
from contextlib import contextmanager
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from unittest.mock import patch

import websocket

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server
from test_workflow import scripted


class Browser:
    def __init__(self, endpoint):
        self.socket = websocket.create_connection(endpoint, suppress_origin=True, timeout=20)
        self.serial = 0
        self.errors = []
        self.call("Runtime.enable")
        self.call("Page.enable")

    def call(self, method, **params):
        self.serial += 1
        self.socket.send(json.dumps(dict(id=self.serial, method=method, params=params)))
        while True:
            msg = json.loads(self.socket.recv())
            if msg.get("method") == "Runtime.exceptionThrown":
                self.errors.append(msg["params"]["exceptionDetails"])
            if msg.get("id") == self.serial:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg["result"]

    def js(self, expr):
        result = self.call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result["result"].get("value")

    def wait(self, expr):
        until = time.monotonic() + 12
        while time.monotonic() < until:
            if self.errors:
                raise RuntimeError(self.errors)
            if self.js(expr):
                return
            time.sleep(.05)
        raise RuntimeError(f"{expr} timed out: {self.js('document.body.innerText.slice(-1200)')}")

    def click(self, selector):
        coords = self.js("""(() => {
            const el = document.querySelector(%s)
            if (!el || el.disabled || !el.getClientRects().length) return null
            el.scrollIntoView({block:'center', inline:'center'})
            const {x,y,width,height} = el.getBoundingClientRect()
            return {x:x+width/2, y:y+height/2}
        })()""" % json.dumps(selector))
        assert coords, f"Unavailable control: {selector}"
        for event in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=event, button="left", clickCount=1, **coords)

    def upload(self, file):
        root = self.call("DOM.getDocument")["root"]["nodeId"]
        file_input = self.call("DOM.querySelector", nodeId=root, selector="#attachments")
        self.call("DOM.setFileInputFiles", nodeId=file_input["nodeId"], files=[str(file)])
        self.wait("bioFlow.filenames().includes(" + json.dumps(file.name) + ")")

    def submit(self, text):
        self.wait("!$('go').disabled")
        self.js(f"$('input').value={json.dumps(text)}")
        self.click("#go")
        self.wait("!$('go').disabled")
        assert not self.errors, self.errors
        return self.js("$('log').lastElementChild.textContent")


@contextmanager
def browser():
    chrome = os.environ.get("CHROME_BIN") or shutil.which("chromium") or shutil.which("google-chrome")
    if not chrome:
        raise RuntimeError("Set CHROME_BIN to Chromium or chrome-headless-shell")
    cache = Path(os.environ.get("BIO_TEST_CACHE", ROOT / "work")).resolve()
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        env = dict(os.environ, HOME=tmp, TMPDIR=tmp, XDG_CONFIG_HOME=tmp, XDG_CACHE_HOME=tmp)
        if os.environ.get("CHROME_LIBRARY_PATH"):
            env["LD_LIBRARY_PATH"] = os.environ["CHROME_LIBRARY_PATH"]
        args = [chrome, "--headless", "--window-size=1440,960", "--no-first-run",
                "--disable-background-networking", "--no-proxy-server", "--disable-extensions",
                "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0",
                "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                "--disable-dev-shm-usage", "--user-data-dir=" + tmp]
        if sys.platform == "darwin":
            # The disposable HOME has no login keychain. Keep Chrome's test keys local.
            args.append("--use-mock-keychain")
        if getattr(os, "geteuid", lambda: -1)() == 0:
            args.append("--no-sandbox")  # isolated CI container running as root
        with subprocess.Popen(args + ["about:blank"], env=env) as proc:
            tab = None
            try:
                port_file = Path(tmp) / "DevToolsActivePort"
                deadline = time.monotonic() + 15
                while not port_file.exists():
                    if proc.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError("Chromium did not start")
                    time.sleep(.05)
                port = port_file.read_text().splitlines()[0]
                local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with local.open(f"http://127.0.0.1:{port}/json/list", timeout=10) as response:
                    page = next(t for t in json.load(response) if t["type"] == "page")
                tab = Browser(page["webSocketDebuggerUrl"])
                tab.profile = Path(tmp)
                yield tab
            finally:
                if tab:
                    # Let Chrome flush the disposable profile before removing it.
                    try:
                        tab.call("Browser.close")
                    except (websocket.WebSocketException, OSError):
                        pass
                    tab.socket.close()
                else:
                    proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(5)


def model_stub():
    """Use a scripted local model for the existing browser exercises."""
    def confirmation():
        return scripted(ask='confirmation')
    def stats():
        return scripted(('namd','column_stats','run.log','TEMP'))
    plans=iter([
        scripted(('pymol','scene')),
        scripted(('pymol','save_selection','selected','site1')),
        scripted(('pymol','restore_selection','@site1')),
        confirmation(),confirmation(),confirmation(),
        scripted(('pymol','color','selected','蓝')),
        scripted(('pymol','show_as','previous','sticks')),
        scripted(('pymol','undo_color')),
        stats(), 'history',
        scripted(('gromacs','lookup','frames.xvg','frame',3,'step'),
                 ('namd','lookup','run.log','TS',10,'TEMP')),
        scripted(ask='file',text='请指定一个附件。'),stats(),
        scripted(('gromacs','density_at_frame','frames.xvg',3)),stats(),
        scripted(('openmm','particles','system.xml')),
        scripted(('openmm','zero_mass_particles','system.xml')),
        scripted(('openmm','total_mass_da','system.xml')),
        scripted(('openmm','particle_mass_da','system.xml',1)),
        scripted(('pymol','count_atoms','selected'),text='选区已复核'),'count',
    ])
    decide=None
    def complete(data,messages,**_):
        nonlocal decide
        last=json.loads(messages[-1]['content'])
        if 'request' in last:
            decide=next(plans)
        if callable(decide):
            action=decide(messages)
        elif 'archive_page' in last:
            page=json.loads(last['archive_page']['text'])
            if decide=='count':
                assert page['receipts'][-1]['call']['tool']=='count_atoms'
                action={'answer':'已找到先前的选区计数回执'}
            else:
                action={'answer':page['answer']}
        else:
            action={'recall_turn':last['workspace']['archived_turns'][-1],'offset':0}
        return {'choices':[{'message':{'content':json.dumps(action)}}]}
    return complete


def exercise(page, folder, complete):
    page.wait("document.readyState==='complete' && window.bioFlow?.enabled")
    assert page.js("provider.value==='rules' && v.getCanvas().width>0")
    page.js("provider.value='local';provider.dispatchEvent(new Event('change'))")
    page.wait("selectedModel()==='test'")
    page.js("model.selectedIndex=1; model.dispatchEvent(new Event('change'))")
    page.wait("document.querySelectorAll('#sequence button').length===3")
    page.click("#sequence button")
    assert page.js("[...chosen]") == [0,1,2,3]
    summary = page.submit("读取当前结构和选区信息")
    assert "12" in summary and "4" in summary, summary
    saved = page.submit("保存选区为 site1")
    assert "site1" in saved, saved
    page.click("#deselect")
    assert page.js("chosen.size") == 0
    restored = page.submit("恢复选区 site1")
    assert page.js("[...chosen]") == [0,1,2,3], restored

    # Both negative and positive confirmation must be tested against real viewer state.
    request = "把选中的染成蓝色，等我确认"
    page.submit(request)
    assert page.js("dyes.size") == 0
    page.click("#cancelAction")
    page.wait("!$('go').disabled")
    assert page.js("dyes.size") == 0
    # A pending action for the old selection must never leak onto a new one.
    page.submit(request)
    page.click("#sequence button:last-of-type")
    assert page.js("[...chosen]") == [8, 9, 10, 11]
    page.click("#confirmAction")
    page.wait("!$('go').disabled")
    assert page.js("dyes.size") == 0
    page.click("#sequence button")
    page.submit(request)
    assert page.js("dyes.size") == 0
    page.click("#confirmAction")
    page.wait("!$('go').disabled")
    assert page.js("dyes.size===4 && [0,1,2,3].every(i => dyes.get(i)===colors.蓝)")
    assert page.js("chosen.size") == 0
    styled = page.submit("把刚才选中的显示成球棍")
    assert page.js("overrides.size===4 && [0,1,2,3].every(i=>overrides.get(i)==='stick')"), styled
    page.submit("撤销上次染色")
    assert page.js("dyes.size===0 && overrides.size===4")

    file = folder / "run.log"
    file.write_text("ETITLE: TS TOTAL TEMP\nENERGY: 10 -9.135 301.125\n"
                    "ETITLE: TS TEMP TOTAL\nENERGY: 20 308.25 -37.5\n")
    page.upload(file)
    result = page.submit("查 run.log 最后一步的温度")
    assert "308.25" in result, result
    history = page.submit("查看上次结果")
    assert "308.25" in history, history
    page.click("#historyBtn")
    page.wait("$('historyPanel').open && $('historyPanel').textContent.includes('site1')")
    page.click("#historyClose")

    curve=folder / "frames.xvg"
    curve.write_text("# time_ps step frame temp_K density\n0.04 10 3 309 940\n0.08 20 1 306 945\n")
    page.upload(curve)
    answer=page.submit("frames.xvg 第 3 帧对应哪一步，再取 run.log 同一步的 TEMP")
    assert "301.125" in answer and page.js("$('log').textContent.includes('lookup')"),answer
    ambiguous=page.submit("查看温度统计")
    assert "指定一个附件" in ambiguous,ambiguous
    assert "308.25" in page.submit("run.log")
    page.click("#chips .fileEntry:nth-child(2) button")
    assert "940" in page.submit("第 3 帧的密度是多少")
    assert "308.25" in page.submit("查 run.log 的末步温度")
    xml=folder / "system.xml"
    xml.write_text('<System><Particles><Particle mass="0"/><Particle mass="3.25"/><Particle mass="4"/></Particles></System>')
    page.upload(xml)
    for request,done in [("粒子总数","共 3 个粒子"),("零质量粒子数","零质量粒子 1 个"),
                         ("粒子总质量","7.25 Da"),("索引为 1 的粒子质量","3.25 Da")]:
        answer=page.submit("system.xml 的"+request)
        assert done in answer,answer

    page.click("#sequence button")
    complete.reset_mock()
    answer = page.submit("按当前选区重新统计原子")
    assert "选区已复核" in answer, answer
    initial = next(json.loads(m["content"]) for c in complete.call_args_list for m in c.args[1]
                   if m["role"]=="user" and '"request"' in m["content"])
    assert initial["workspace"]["selected"] == 4
    assert "-9.135" not in json.dumps(initial["workspace"])
    recalled = page.submit("把上次选区统计的回执找出来")
    assert "已找到先前的选区计数回执" in recalled, recalled
    page.js("model.selectedIndex=0; model.dispatchEvent(new Event('change'))")
    page.wait("bioSelection.context().saved.length===0")
    page.click("#historyBtn")
    page.wait("$('historyPanel').open")
    assert "site1" not in page.js("$('historyPanel').textContent")
    print("Browser smoke passed: view, selection, confirmation, undo, table, history and model dispatch.")


class QuietHandler(server.Handler):
    def log_request(self, code="-", size="-"):
        if int(code) >= 400:
            super().log_request(code, size)


def main():
    with server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as http:
        server.host = server.workbench.HOST = f"127.0.0.1:{http.server_port}"
        threading.Thread(target=http.serve_forever, daemon=True).start()
        try:
            with patch.object(server, "catalog", return_value={"models":["test"]}), \
                 patch.object(server, "complete", side_effect=model_stub()) as complete, browser() as page:
                page.call("Page.navigate", url="http://" + server.host + "/")
                exercise(page, page.profile, complete)
        finally:
            http.shutdown()


if __name__ == "__main__":
    main()
