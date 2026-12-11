# -*- coding: utf-8 -*-
"""极简 WebDriver 客户端：直接走 W3C HTTP 协议，规避 selenium 客户端与 ChromeDriver 157 的兼容问题。"""
import base64
import json
import os
import random
import socket
import subprocess
import time
import http.client

HERE = os.path.dirname(os.path.abspath(__file__))
DRIVER_PATH = os.path.join(HERE, "chromedriver.exe")
CHROME_PATH = r"C:/Program Files/Google/Chrome/Application/chrome.exe"


class WDError(Exception):
    pass


class WD(object):
    def __init__(self, args=None, width=1600, height=900, headless=True, prefs=None):
        self.port = self._free_port()
        log = open(os.path.join(HERE, "chromedriver_run.log"), "a")
        self.proc = subprocess.Popen([DRIVER_PATH, "--port=%d" % self.port],
                                     stdout=log, stderr=subprocess.STDOUT)
        self._wait_ready()
        a = ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
             "--lang=zh-CN", "--force-device-scale-factor=1",
             "--window-size=%d,%d" % (width, height)]
        if headless:
            a.insert(0, "--headless=new")
        a.extend(args or [])
        caps = {"capabilities": {"alwaysMatch": {
            "browserName": "chrome",
            "pageLoadStrategy": "normal",
            "goog:chromeOptions": {"args": a, "binary": CHROME_PATH,
                                   "prefs": prefs or {}}}}}
        r = self._http("POST", "/session", caps)
        self.sid = r["sessionId"]

    # ---------- 底层 ----------
    @staticmethod
    def _free_port():
        for _ in range(50):
            p = random.randint(20000, 30000)
            s = socket.socket()
            try:
                s.bind(("127.0.0.1", p))
                s.close()
                return p
            except OSError:
                s.close()
        raise WDError("没有可用端口")

    def _wait_ready(self):
        for _ in range(100):
            try:
                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
                conn.request("GET", "/status")
                body = conn.getresponse().read()
                conn.close()
                if b'"ready":true' in body.replace(b" ", b""):
                    return
            except Exception:
                pass
            time.sleep(0.3)
        raise WDError("chromedriver 未就绪")

    def _http(self, method, path, body=None, timeout=120):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        data = json.dumps(body) if body is not None else None
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        conn.request(method, path, data, headers)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        txt = raw.decode(errors="ignore")
        if resp.status >= 400:
            raise WDError("%s %s -> %s %s" % (method, path, resp.status, txt[:300]))
        try:
            return json.loads(txt).get("value")
        except Exception:
            return txt

    def _cmd(self, method, path, body=None, timeout=120):
        return self._http(method, "/session/%s%s" % (self.sid, path), body, timeout)

    # ---------- 常用动作 ----------
    def get(self, url):
        return self._cmd("POST", "/url", {"url": url})

    def url(self):
        return self._cmd("GET", "/url")

    def title(self):
        return self._cmd("GET", "/title")

    def js(self, script, *args):
        return self._cmd("POST", "/execute/sync", {"script": script, "args": list(args)})

    def shot(self, path):
        data = self._cmd("GET", "/screenshot")
        with open(path, "wb") as f:
            f.write(base64.b64decode(data))
        return path

    def find(self, css):
        return self._cmd("POST", "/element", {"using": "css selector", "value": css})

    def find_id(self, css):
        v = self._cmd("POST", "/element", {"using": "css selector", "value": css})
        if not v:
            return None
        return v.get("element-6066-11e4-a52e-4f735466cecf") or list(v.values())[0]

    def click(self, el):
        self._cmd("POST", "/element/%s/click" % el, {})

    def el_upload(self, el, path):
        """给 input[type=file] 设置文件路径"""
        self._cmd("POST", "/element/%s/value" % el, {"text": path, "value": [path]})

    def type(self, el, text, clear=True):
        if clear:
            self._cmd("POST", "/element/%s/clear" % el, {})
        self._cmd("POST", "/element/%s/value" % el, {"text": text, "value": list(text)})

    def quit(self):
        try:
            self._cmd("DELETE", "", None, timeout=10)
        except Exception:
            pass
        try:
            self.proc.terminate()
        except Exception:
            pass

    # ---------- 封装 ----------
    def wait_js(self, script, timeout=20, interval=0.3):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.js(script):
                    return True
            except WDError:
                pass
            time.sleep(interval)
        return False

    def wait_css(self, css, timeout=20):
        return self.wait_js("return !!document.querySelector(%s);" % json.dumps(css), timeout)
