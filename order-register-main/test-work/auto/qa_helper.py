# -*- coding: utf-8 -*-
"""测试业务辅助函数（基于 wd.py 极简 WebDriver 客户端）"""
import json
import os
import subprocess
import time

from wd import WD, WDError

BASE = "http://localhost:8080"
API = "http://localhost:8081"
REDIS_CLI = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
EV_DIR = r"C:/Users/Liuqsh21/OneDrive/桌面/order-register-main/test-work/03-evidence"

SET_INPUT_JS = """
(function(el, v){
    el.focus();
    el.value = v;
    el.dispatchEvent(new Event('input', {bubbles:true}));
    el.dispatchEvent(new Event('change', {bubbles:true}));
    el.blur();
})(arguments[0], arguments[1]);
"""


def redis_get(key):
    out = subprocess.check_output([REDIS_CLI, "get", key]).decode(errors="ignore").strip()
    return out


def new_driver(width=1600, height=900, prefs=None):
    return WD(width=width, height=height, prefs=prefs)


def login(d, username="admin", password="123456"):
    """UI 登录：先清空本地登录态，再从页面验证码图片 URL 提取 captchaId 并从 Redis 取码"""
    d.get(BASE + "/#/login")
    time.sleep(1.0)
    d.js("""
        try {
            localStorage.clear();
            document.cookie.split(';').forEach(function(c){
                var n = c.split('=')[0].trim();
                if (n) document.cookie = n + '=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
            });
        } catch(e) {}
        return 1;
    """)
    d.get(BASE + "/#/login")
    time.sleep(2.0)
    src = None
    for _ in range(20):
        try:
            src = d.js("var i=document.querySelector(\"img[src*='captcha']\"); return i ? i.src : null;")
            if src:
                break
        except WDError:
            pass
        time.sleep(0.8)
    if not src:
        raise WDError("登录页验证码图片未加载")
    cid = str(src).rstrip("/").split("/")[-1]
    code = redis_get(cid)
    d.js("""
        var pane = document.querySelector('.ivu-tabs-tabpane-active') || document;
        var ins = pane.querySelectorAll('input.ivu-input');
        function setV(el, v){ el.focus(); el.value=v;
            el.dispatchEvent(new Event('input',{bubbles:true}));
            el.dispatchEvent(new Event('change',{bubbles:true})); }
        setV(ins[0], arguments[0]); setV(ins[1], arguments[1]); setV(ins[2], arguments[2]);
    """, username, password, code)
    time.sleep(0.3)
    d.js("document.querySelector('button.login-btn').click();")
    # 等待跳转离开登录页
    for _ in range(60):
        try:
            if "login" not in str(d.url()):
                break
        except WDError:
            pass
        time.sleep(0.5)
    time.sleep(1.5)


def goto_page(d, route):
    """整页导航到目标路由（触发动态菜单路由注册），最多重试3次"""
    for _ in range(3):
        d.get(BASE + "/#/" + route)
        for _ in range(8):
            time.sleep(1.0)
            try:
                if d.js("return !!document.querySelector('.ivu-table-tbody') || "
                        "document.body.innerText.indexOf('科室医生')>=0;"):
                    time.sleep(1.2)
                    if d.js("return !!document.querySelector('.ivu-table-tbody');"):
                        return True
            except WDError:
                pass
        try:
            d.js("window.location.reload();")
        except WDError:
            pass
        time.sleep(2.0)
    return False


def shot(d, name):
    path = os.path.join(EV_DIR, name)
    d.shot(path)
    print("SAVED:", name)
    return path


def toast_text(d):
    return d.js("""
        var els = document.querySelectorAll('.ivu-message .ivu-message-notice-content');
        var out=[]; els.forEach(function(e){ out.push(e.innerText.trim()); });
        return out.join(' | ');
    """) or ""


def wait_message(d, timeout=5):
    """轮询等待提示出现，返回提示文本"""
    end = time.time() + timeout
    last = ""
    while time.time() < end:
        t = toast_text(d)
        if t and t != last:
            last = t
            time.sleep(0.2)
        time.sleep(0.2)
    return last


def modal_text(d):
    return d.js("""
        var els = document.querySelectorAll('.ivu-modal-body, .ivu-modal-confirm-body');
        var out=[]; els.forEach(function(e){ if(e.offsetParent!==null) out.push(e.innerText.trim()); });
        return out.join(' | ');
    """) or ""


def click_button_by_text(d, text):
    return d.js("""
        var btns = document.querySelectorAll('button');
        for (var i=0;i<btns.length;i++){
            var b = btns[i];
            if (b.offsetParent!==null && b.innerText.trim()===arguments[0]){
                b.click(); return true;
            }
        }
        return false;
    """, text)


def table_rows(d):
    """返回表格每行的单元格文本数组"""
    return d.js("""
        var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
        var out = [];
        rows.forEach(function(r){
            var cells = r.querySelectorAll('td .ivu-table-cell');
            var line = [];
            cells.forEach(function(c){ line.push(c.innerText.trim()); });
            out.push(line);
        });
        return out;
    """) or []


def set_input_by_placeholder(d, placeholder, value):
    return d.js("""
        var el = document.querySelector("input.ivu-input[placeholder='"+arguments[0]+"']");
        if (!el) return false;
        el.focus(); el.value = arguments[1];
        el.dispatchEvent(new Event('input',{bubbles:true}));
        el.dispatchEvent(new Event('change',{bubbles:true}));
        return true;
    """, placeholder, value)
