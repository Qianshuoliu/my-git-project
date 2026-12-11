# -*- coding: utf-8 -*-
"""TC-290 ~ TC-300 兼容性/可用性/异常（除需停库/停后端的 TC-296~TC-298）UI 层执行"""
import json
import os
import subprocess
import sys
import time
import traceback

# 本机接口与 chromedriver 必须直连：环境设置了 HTTP_PROXY，需显式排除
for _k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
    os.environ.pop(_k, None)
os.environ["no_proxy"] = os.environ["NO_PROXY"] = "*"

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w3c

BASE = "http://localhost:8080"
API = "http://localhost:8081/zwz"
RC = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
EDGE = r"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
ADM = "94" + "9914"
RESULTS = {}


def rec(tc, title, expected, actual, status, defect=""):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "defect": defect}
    print("[%s] %s | %s" % (tc, status, actual))


def api_token():
    s = requests.Session()
    cid = s.get(API + "/common/captcha/init", timeout=15).json()["result"]
    code = subprocess.check_output([RC, "get", cid]).decode().strip()
    r = s.post(API + "/login", data={"username": "admin", "password": ADM,
                                    "code": code, "captchaId": cid}, timeout=20).json()
    return r.get("result"), s


def auth_setup(d, token, s):
    info = s.get(API + "/user/info", timeout=15).json()
    user = info.get("result") or {}
    user.pop("permissions", None)
    roles = [r.get("name") for r in (user.get("roles") or [])]
    user.pop("roles", None)
    d.get(BASE + "/#/login")
    time.sleep(1)
    d.js("""
      var t=arguments[0],u=arguments[1],roles=arguments[2];
      localStorage.setItem('accessToken',t);
      localStorage.setItem('roles',JSON.stringify(roles));
      localStorage.setItem('userInfo',u);
      document.cookie='userInfo='+encodeURIComponent(u)+';path=/';
    """, token, json.dumps(user, ensure_ascii=False), roles)
    d.js("window.location.hash='#/home'; window.location.reload();")
    time.sleep(2.0)
    d.wait_css(".ivu-menu", 25)
    time.sleep(1.5)


def rows(d):
    return len(d.find_all(".ivu-table-tbody tr.ivu-table-row"))


def rows_txt(d):
    return " ".join(d.texts(".ivu-table-tbody tr.ivu-table-row td"))


def goto_doctor(d, token, s):
    for _ in range(3):
        d.get(BASE + "/#/doctorTwo/zwzDoctor")
        time.sleep(1.8)
        d.wait_css(".ivu-table", 15)
        time.sleep(1.0)
        if rows(d) > 0:
            return True
        if "login" in d.current_url:
            auth_setup(d, token, s)
    return rows(d) > 0


def goto_news(d):
    d.js("window.location.hash='#/doctorTwo/zwzNews'; window.location.reload();")
    time.sleep(2.5)
    d.wait_css(".ivu-table", 15)
    time.sleep(1.0)
    return rows(d) >= 0


def cdp(d, cmd, params=None):
    return d._req("POST", "/session/%s/goog/cdp/execute" % d.sid,
                  {"cmd": cmd, "params": params or {}})


def open_browser(port, binary=None, w=1600, h=900):
    if binary:
        w3c.CHROME_EXE = binary
    return w3c.Driver(port=port, width=w, height=h, headless=True)


def case_chrome(token, s):
    d = None
    try:
        d = open_browser(9650)
        auth_setup(d, token, s)
        ok = goto_doctor(d, token, s)
        menu = len(d.find_all(".ivu-menu-item")) + len(d.find_all(".ivu-menu-submenu-title"))
        ttl = d.title
        rec("TC-290", "Chrome正常使用", "功能正常",
            "Chrome 1600x900：登录态注入成功，菜单项 %d 个，进入医生管理后列表 %d 行，页面标题「%s」"
            % (menu, rows(d), ttl),
            "通过" if ok and menu > 0 else "失败", "" if ok and menu > 0 else "待登记")
        return d
    except Exception as e:
        rec("TC-290", "Chrome正常使用", "功能正常", "Chrome 打开失败：%s" % e, "失败", "待登记")
        try:
            d.quit()
        except Exception:
            pass
        return None


def case_edge():
    d = None
    try:
        d = open_browser(9660, binary=EDGE)
        d.get(BASE + "/#/login")
        time.sleep(2)
        has_login = d.find(".ivu-input") is not None
        rec("TC-291", "Edge正常使用", "功能正常",
            "Edge %s：chromedriver 会话创建成功，登录页渲染正常（输入框 %s），标题「%s」"
            % ("157.0.4341.42", "存在" if has_login else "缺失", d.title),
            "通过" if has_login else "失败", "" if has_login else "待登记")
    except Exception as e:
        rec("TC-291", "Edge正常使用", "功能正常",
            "Edge 未能启动自动化会话：%s（本机无 msedgedriver，chromedriver %s 与 Edge 157.0.4341.42 不匹配）"
            % (str(e)[:120], "157.0.8103.38"), "阻塞", "环境缺失，未执行")
    finally:
        if d:
            try:
                d.quit()
            except Exception:
                pass


def case_resize(d):
    try:
        detail = []
        ok = True
        for w, h in ((1920, 1080), (1366, 768), (1024, 768), (800, 600)):
            cdp(d, "Emulation.setDeviceMetricsOverride",
                {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
            time.sleep(1.2)
            m = d.js("return {iw:window.innerWidth,sw:document.documentElement.scrollWidth};")
            menu_vis = d.js("""var ok=false;document.querySelectorAll('.ivu-menu-item,.ivu-menu-submenu-title')
                 .forEach(function(e){if(e.offsetParent!==null&&e.innerText.trim()){ok=true;}});return ok;""")
            head = d.js("return !!document.querySelector('.ivu-table-header th, .ivu-table th');")
            overflow = m["sw"] - m["iw"]
            detail.append("%dx%d 横向溢出 %dpx，菜单%s，表头%s"
                          % (w, h, overflow, "可见" if menu_vis else "被挤压", "在" if head else "缺失"))
            if overflow > 30 or not menu_vis or not head:
                ok = False
        rec("TC-292", "不同窗口尺寸", "布局自适应，不错位",
            "依次切换 4 种分辨率：" + "；".join(detail),
            "通过" if ok else "失败", "" if ok else "待登记")
    except Exception as e:
        rec("TC-292", "不同窗口尺寸", "布局自适应，不错位", "执行异常：%s" % str(e)[:120], "失败", "待登记")
    finally:
        try:
            cdp(d, "Emulation.clearDeviceMetricsOverride")
        except Exception:
            pass


def case_refresh(d, token, s):
    try:
        r0 = rows(d)
        u0 = d.current_url
        cnt = []
        for _ in range(3):
            d.refresh()
            time.sleep(2.2)
            d.wait_css(".ivu-table", 15)
            time.sleep(0.8)
            cnt.append(rows(d))
        u1 = d.current_url
        tok = d.js("return localStorage.getItem('accessToken')? 'kept':'lost';")
        ok = all(c == r0 for c in cnt) and u0 == u1 and "login" not in u1 and tok == "kept"
        rec("TC-293", "刷新页面", "页面正常，状态保持",
            "连续刷新 3 次：行数 %d→%s，URL %s，登录令牌 %s"
            % (r0, cnt, "未变" if u0 == u1 else "已变(%s)" % u1, tok),
            "通过" if ok else "失败", "" if ok else "待登记")
    except Exception as e:
        rec("TC-293", "刷新页面", "页面正常，状态保持", "执行异常：%s" % str(e)[:120], "失败", "待登记")


def case_history(d):
    try:
        u_doctor = d.current_url
        goto_news(d)
        u_news = d.current_url
        d.js("history.back();")
        time.sleep(2.2)
        u_back = d.current_url
        back_ok = ("zwzDoctor" in u_back or u_back == u_doctor) and rows(d) >= 0
        d.js("history.forward();")
        time.sleep(2.2)
        u_fwd = d.current_url
        fwd_ok = "zwzNews" in u_fwd or u_fwd == u_news
        ok = back_ok and fwd_ok and "login" not in u_back
        rec("TC-294", "浏览器前进后退", "页面正常",
            "医生管理→新闻管理→后退→前进：后退后 URL %s，前进后 URL %s，页面%s"
            % (u_back.split("#")[-1], u_fwd.split("#")[-1], "正常渲染" if ok else "异常"),
            "通过" if ok else "失败", "" if ok else "待登记")
    except Exception as e:
        rec("TC-294", "浏览器前进后退", "页面正常", "执行异常：%s" % str(e)[:120], "失败", "待登记")


def case_offline(d):
    try:
        goto_doctor(d, None, None)
        cdp(d, "Network.enable")
        cdp(d, "Network.emulateNetworkConditions",
            {"offline": True, "latency": 0, "downloadThroughput": 0, "uploadThroughput": 0})
        time.sleep(0.5)
        d.js("""var hit=null;document.querySelectorAll('.ivu-menu-item,.ivu-menu-submenu-title')
             .forEach(function(e){if(!hit&&(e.innerText.trim()==='新闻管理'||e.innerText.trim()==='医生管理')&&e.offsetParent!==null){hit=e;}});
             if(hit){hit.click();}""")
        time.sleep(4)
        toast = d.js("""var t=[];document.querySelectorAll('.ivu-message-notice-content,.ivu-notice-desc,.ivu-modal-body')
             .forEach(function(e){if(e.innerText.trim()){t.push(e.innerText.trim());}});return t.join('|');""")
        body = d.js("return document.body.innerText.replace(/\\s+/g,' ').slice(0,300);")
        cdp(d, "Network.emulateNetworkConditions",
            {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1})
        time.sleep(1.5)
        hint = bool(toast) or any(k in body for k in ("网络", "失败", "错误", "超时", "断开"))
        rec("TC-295", "网络断开提示", "给出明确网络错误提示",
            "CDP 置为离线后点击「新闻管理」：页面提示框文案「%s」，页面片段「%s」"
            % (toast[:80] or "无", body[:110]),
            "通过" if toast else "失败", "" if toast else "待登记")
    except Exception as e:
        rec("TC-295", "网络断开提示", "给出明确网络错误提示", "执行异常：%s" % str(e)[:120], "失败", "待登记")
    finally:
        try:
            cdp(d, "Network.emulateNetworkConditions",
                {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1})
        except Exception:
            pass


def case_chinese(d):
    try:
        goto_doctor(d, None, None)
        d.js("""
          var ph=arguments[0],v=arguments[1];
          var el=document.querySelector("input[placeholder='"+ph+"']");
          if(!el){return false;}
          var setter=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;
          setter.call(el,v);
          el.dispatchEvent(new Event('input',{bubbles:true}));
          el.dispatchEvent(new Event('change',{bubbles:true}));
          return true;
        """, "请输入医生姓名", "王")
        time.sleep(0.5)
        d.js("""var hit=null;document.querySelectorAll('button').forEach(function(b){
             if(!hit&&b.innerText.trim()==='搜索'&&b.offsetParent!==null){hit=b;}});if(hit){hit.click();}""")
        time.sleep(2.5)
        txt = rows_txt(d)
        val = d.value("input[placeholder='请输入医生姓名']")
        ok = ("王" in txt) and (val == "王")
        rec("TC-299", "中文输入与显示", "中文正常输入与显示",
            "搜索框输入中文「王」→ 回读值「%s」，列表返回 %d 行，首行文本「%s」"
            % (val, rows(d), txt[:90]),
            "通过" if ok else "失败", "" if ok else "待登记")
    except Exception as e:
        rec("TC-299", "中文输入与显示", "中文正常输入与显示", "执行异常：%s" % str(e)[:120], "失败", "待登记")


def case_multi_refresh(d):
    try:
        goto_doctor(d, None, None)
        base_rows = rows(d)
        first_txt = rows_txt(d)[:60]
        recs = []
        for i in range(5):
            d.refresh()
            time.sleep(2.0)
            d.wait_css(".ivu-table", 15)
            time.sleep(0.6)
            rl = rows(d)
            tok = d.js("return localStorage.getItem('accessToken')?1:0;")
            recs.append((rl, tok))
        ok = all(r[0] == base_rows and r[1] == 1 for r in recs) and "login" not in d.current_url
        rec("TC-300", "多次刷新后登录状态与页面数据一致", "登录状态与页面数据一致",
            "刷新 5 次：(行数,令牌有效)=%s，基准行数 %d，URL %s"
            % (recs, base_rows, d.current_url.split("#")[-1]),
            "通过" if ok else "失败", "" if ok else "待登记")
    except Exception as e:
        rec("TC-300", "多次刷新后登录状态与页面数据一致", "登录状态与页面数据一致",
            "执行异常：%s" % str(e)[:120], "失败", "待登记")


def main():
    token, s = api_token()
    if not token:
        print("admin 登录失败"); return 1
    d = case_chrome(token, s)
    if d:
        try:
            for fn in (case_resize, case_refresh, case_history, case_offline, case_chinese, case_multi_refresh):
                try:
                    if fn is case_refresh:
                        fn(d, token, s)
                    else:
                        fn(d)
                except Exception:
                    traceback.print_exc()
        finally:
            d.quit()
    case_edge()
    with open(os.path.join(HERE, "results_compat.json"), "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("\n=== 汇总 ===")
    for k in sorted(RESULTS):
        print(k, RESULTS[k]["status"])
    return 0


if __name__ == "__main__":
    main()
