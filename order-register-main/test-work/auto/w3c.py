# -*- coding: utf-8 -*-
"""极简 W3C WebDriver 客户端（HTTP + JSON），用于本项目 UI 自动化。

背景：本机 Selenium 4.33 与该 Chrome 157 / ChromeDriver 157 组合在部分命令上
返回 "unhandled request"，故直接用 W3C 协议驱动 chromedriver（无第三方依赖）。
"""
import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

DRIVER_EXE = r"C:/Users/Liuqsh21/drivers/chromedriver-win64/chromedriver.exe"
CHROME_EXE = r"C:/Program Files/Google/Chrome/Application/chrome.exe"


class Driver:
    def __init__(self, port=9611, width=1600, height=900, headless=True, timeout=60, prefs=None):
        self.port = self._free_port(port)
        self.timeout = timeout
        self.proc = subprocess.Popen([DRIVER_EXE, "--port=%d" % port],
                                     stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        self._wait_port()
        args = ["--window-size=%d,%d" % (width, height), "--no-sandbox",
                "--disable-gpu", "--lang=zh-CN", "--force-device-scale-factor=1",
                "--disable-features=Translate"]
        if headless:
            args.insert(0, "--headless=new")
        caps = {"capabilities": {"alwaysMatch": {
            "browserName": "chrome",
            "goog:chromeOptions": {"args": args, "binary": CHROME_EXE}}}}
        if prefs:
            caps["capabilities"]["alwaysMatch"]["goog:chromeOptions"]["prefs"] = prefs
        self.sid = self._req("POST", "/session", caps)["value"]["sessionId"]

    # ---------- 底层 ----------
    @staticmethod
    def _free_port(start):
        import socket
        for p in range(start, start + 60):
            s = socket.socket()
            try:
                s.bind(("127.0.0.1", p))
                s.close()
                return p
            except OSError:
                s.close()
                continue
        return start

    def _wait_port(self):
        for _ in range(80):
            try:
                urllib.request.urlopen("http://127.0.0.1:%d/status" % self.port, timeout=1)
                return
            except Exception:
                time.sleep(0.25)
        raise RuntimeError("chromedriver 未就绪")

    def _req(self, method, path, payload=None):
        url = "http://127.0.0.1:%d%s" % (self.port, path)
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        r = urllib.request.Request(url, data=data, method=method,
                                   headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=self.timeout) as f:
                return json.loads(f.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")
            try:
                info = json.loads(body)["value"]
            except Exception:
                info = {"error": str(e.code), "message": body[:200]}
            if info.get("error") == "no such element":
                return {"value": None}
            raise RuntimeError("%s %s -> %s %s" % (method, path, info.get("error"), info.get("message", "")[:160]))

    # ---------- 基础动作 ----------
    def get(self, url):
        self._req("POST", "/session/%s/url" % self.sid, {"url": url})

    @property
    def current_url(self):
        return self._req("GET", "/session/%s/url" % self.sid)["value"]

    @property
    def title(self):
        return self._req("GET", "/session/%s/title" % self.sid)["value"]

    def refresh(self):
        self._req("POST", "/session/%s/refresh" % self.sid, {})

    def find_all(self, css):
        v = self._req("POST", "/session/%s/elements" % self.sid,
                      {"using": "css selector", "value": css})["value"]
        return v or []

    def find(self, css):
        els = self.find_all(css)
        return els[0] if els else None

    def el_id(self, el):
        return el["element-6066-11e4-a52e-4f735466cecf"]

    def text(self, css, default=""):
        el = self.find(css)
        if not el:
            return default
        v = self._req("GET", "/session/%s/element/%s/text" % (self.sid, self.el_id(el)))["value"]
        return (v or "").strip()

    def texts(self, css):
        out = []
        for el in self.find_all(css):
            v = self._req("GET", "/session/%s/element/%s/text" % (self.sid, self.el_id(el)))["value"]
            out.append((v or "").strip())
        return out

    def attr(self, css, name, index=0):
        els = self.find_all(css)
        if len(els) <= index:
            raise RuntimeError("元素不存在: %s[%d]" % (css, index))
        return self._req("GET", "/session/%s/element/%s/attribute/%s" % (self.sid, self.el_id(els[index]), name))["value"]

    def value(self, css, index=0):
        els = self.find_all(css)
        if len(els) <= index:
            raise RuntimeError("元素不存在: %s[%d]" % (css, index))
        return self._req("GET", "/session/%s/element/%s/property/value" % (self.sid, self.el_id(els[index])))["value"]

    def type(self, css, value, index=0):
        els = self.find_all(css)
        if len(els) <= index:
            raise RuntimeError("输入框不存在: %s[%d]" % (css, index))
        eid = self.el_id(els[index])
        self._req("POST", "/session/%s/element/%s/clear" % (self.sid, eid), {})
        if value != "":
            self._req("POST", "/session/%s/element/%s/value" % (self.sid, eid),
                      {"text": str(value), "value": list(str(value))})

    def click_css(self, css, index=0):
        els = self.find_all(css)
        if len(els) <= index:
            raise RuntimeError("元素不存在: %s[%d]" % (css, index))
        self.click_el(els[index])

    def click_el(self, el):
        self._req("POST", "/session/%s/element/%s/click" % (self.sid, self.el_id(el)), {})

    def js(self, script, *args):
        payload = {"script": script, "args": list(args)}
        return self._req("POST", "/session/%s/execute/sync" % self.sid, payload)["value"]

    def shot(self, path):
        png = self._req("GET", "/session/%s/screenshot" % self.sid)["value"]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(base64.b64decode(png))
        return path

    # ---------- 等待 ----------
    def wait(self, cond, timeout=15, interval=0.3):
        end = time.time() + timeout
        while time.time() < end:
            try:
                r = cond()
                if r:
                    return r
            except Exception:
                pass
            time.sleep(interval)
        return None

    def wait_css(self, css, timeout=15):
        return self.wait(lambda: self.find(css), timeout)

    def wait_url(self, kw, timeout=20, negate=False):
        def c():
            u = self.current_url
            return (kw not in u) if negate else (kw in u)
        return self.wait(c, timeout)

    def quit(self):
        try:
            self._req("DELETE", "/session/%s" % self.sid)
        except Exception:
            pass
        try:
            self.proc.terminate()
        except Exception:
            pass
