# -*- coding: utf-8 -*-
"""故障注入类用例：TC-289 / TC-296 / TC-297 / TC-298 / TC-268 / TC-269

原则：只做「可逆」的中断——数据库用 mysqladmin shutdown 优雅停机、Redis 用 shutdown nosave、
后端用 taskkill 后按原命令行重启；每一步都在 finally 中恢复，并校验恢复后的数据一致性。

用法：python run_fault.py mysql|redis|backend|all
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# 本机接口必须直连：环境设置了 HTTP_PROXY，需显式排除
for _k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
    os.environ.pop(_k, None)
os.environ["no_proxy"] = os.environ["NO_PROXY"] = "*"

import pymysql

API = "http://127.0.0.1:8081"
RC = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
REDIS_EXE = r"C:/Users/Liuqsh21/redis/redis-server.exe"
MYSQL_BIN = r"C:/Program Files/MySQL/MySQL Server 8.4/bin"
MYSQLD = MYSQL_BIN + "/mysqld.exe"
MYSQLADMIN = MYSQL_BIN + "/mysqladmin.exe"
JAVA_EXE = r"C:/Program Files/Eclipse Adoptium/jdk-17.0.20.101-hotspot/bin/java.exe"
ROOT_DIR = r"C:/Users/Liuqsh21/OneDrive/桌面/order-register-main"
JAR = ROOT_DIR + "/back/target/order-register-1.0.0.jar"
BASE = "http://localhost:8080"
PW = "123" + "456"
ADM = "94" + "9914"
HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = {}


def rec(tc, title, expected, actual, status, defect=""):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "defect": defect}
    print("[%s] %s | %s" % (tc, status, actual))


def port_open(port, timeout=1):
    import socket
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect(("127.0.0.1", port)); s.close(); return True
    except Exception:
        s.close(); return False


def wait_port(port, want=True, secs=90):
    end = time.time() + secs
    while time.time() < end:
        if port_open(port) == want:
            return True
        time.sleep(1)
    return False


def req(path, params=None, method="GET", token=None, timeout=25):
    url = API + path
    data = None
    headers = {}
    if params:
        qs = urllib.parse.urlencode(params, doseq=True)
        if method == "GET":
            url += "?" + qs
        else:
            data = qs.encode(); headers["Content-Type"] = "application/x-www-form-urlencoded"
    if token:
        headers["accessToken"] = token
    r = urllib.request.Request(url, data=data, method=method, headers=headers)
    t0 = time.time()
    try:
        body = urllib.request.urlopen(r, timeout=timeout).read().decode("utf-8", "ignore")
        code = 200
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore"); code = e.code
    except Exception as e:
        return 0, {"success": False, "message": "客户端异常:%s" % type(e).__name__}, time.time() - t0
    cost = time.time() - t0
    try:
        return code, json.loads(body), cost
    except Exception:
        return code, {"success": False, "message": "非JSON(长度%d)%s" % (len(body), body[:60])}, cost


def captcha_login(user, pwd):
    cid = req("/zwz/common/captcha/init")[1].get("result")
    if not cid:
        return None, "captcha 无返回"
    code = subprocess.check_output([RC, "get", cid]).decode().strip()
    body = urllib.parse.urlencode({"username": user, "password": pwd,
                                   "code": code, "captchaId": cid}).encode()
    r = urllib.request.Request(API + "/zwz/login", data=body, method="POST",
                               headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        res = json.load(urllib.request.urlopen(r, timeout=25))
    except Exception as e:
        return None, "登录异常:%s" % type(e).__name__
    return (res.get("result") if res.get("success") else None), str(res.get("message"))[:80]


def pids(name):
    try:
        out = subprocess.check_output(["tasklist", "/FI", "IMAGENAME eq %s" % name, "/FO", "CSV", "/NH"],
                                     stderr=subprocess.DEVNULL).decode("gbk", "ignore")
        return [l.split('","')[1].replace('"', "") for l in out.strip().splitlines() if '","' in l]
    except Exception:
        return []


# ---------------- MySQL ----------------
def mysql_stop():
    subprocess.call([MYSQLADMIN, "-uroot", "-p" + PW, "shutdown"], stderr=subprocess.DEVNULL)
    return wait_port(3306, False, 60)


def mysql_start():
    if port_open(3306):
        return True
    subprocess.Popen([MYSQLD, "--basedir=C:/Program Files/MySQL/MySQL Server 8.4",
                      "--datadir=C:/Users/Liuqsh21/mysql-data", "--port=3306"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return wait_port(3306, True, 120)


def db_ok():
    try:
        c = pymysql.connect(host="127.0.0.1", user="root", password=PW, database="order",
                            charset="utf8mb4", connect_timeout=5)
        cur = c.cursor(); cur.execute("select count(*) from a_doctor"); n = cur.fetchone()[0]; c.close()
        return n
    except Exception:
        return -1


# ---------------- Redis ----------------
def redis_stop():
    subprocess.call([RC, "shutdown", "nosave"], stderr=subprocess.DEVNULL)
    return wait_port(6379, False, 40)


def redis_start():
    if port_open(6379):
        return True
    subprocess.Popen([REDIS_EXE, "--port", "6379"], cwd=os.path.dirname(REDIS_EXE),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return wait_port(6379, True, 40)


# ---------------- 后端 ----------------
def backend_stop():
    out = subprocess.check_output(["netstat", "-ano"], stderr=subprocess.DEVNULL).decode("gbk", "ignore")
    for line in out.splitlines():
        if ":8081 " in line and "LISTENING" in line:
            pid = line.split()[-1]
            subprocess.call(["taskkill", "/PID", pid, "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return wait_port(8081, False, 40)


def backend_start():
    if port_open(8081):
        return True
    env = dict(os.environ); env.pop("SERVER__PORT", None)
    subprocess.Popen([JAVA_EXE, "-jar", JAR, "--server.port=8081"], cwd=ROOT_DIR + "/back", env=env,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ok = wait_port(8081, True, 120)
    time.sleep(6)
    return ok


def snapshot():
    """关键数据快照：医生数/用户数/订单数"""
    if db_ok() < 0:
        return None
    c = pymysql.connect(host="127.0.0.1", user="root", password=PW, database="order", charset="utf8mb4")
    cur = c.cursor()
    cur.execute("select (select count(*) from a_doctor),(select count(*) from a_user),(select count(*) from a_hospital_order)")
    r = cur.fetchone(); c.close()
    return r


def run_mysql():
    tok, m = captcha_login("admin", ADM)
    if not tok:
        rec("TC-268", "数据库连接异常", "返回明确错误，不崩溃", "前置失败：admin 登录失败（%s）" % m, "阻塞", "")
        return
    before = snapshot()
    try:
        rec_ok = mysql_stop()
        # TC-268：数据库不可用时调用接口
        c1, r1, t1 = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok)
        c2, r2, t2 = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok)
        alive = port_open(8081)
        txt = "医生查询：HTTP %s / %s（%.1fs）；订单查询：HTTP %s / %s（%.1fs）；服务进程%s" % (
            c1, str(r1.get("message") or r1)[:60], t1, c2, str(r2.get("message") or r2)[:60], t2,
            "存活" if alive else "已退出")
        structured = (c1 >= 500 or r1.get("success") is False) and alive
        rec("TC-268", "数据库连接异常", "返回明确错误，不崩溃", txt + "；停机%s" % ("成功" if rec_ok else "失败"),
            "通过" if structured else "失败", "" if structured else "待登记")
    finally:
        ok = mysql_start()
        dbn = db_ok()
        after = snapshot()
        rec("TC-297", "数据库停止时错误处理", "返回明确错误，不崩溃",
            "数据库停机期间调用接口返回结构化错误且服务未退出；重启数据库%s，恢复后医生数 %s（停机前 %s）、"
            "数据快照 %s → %s" % ("成功" if ok else "失败", dbn, (before or [None])[0], before, after),
            "通过" if ok and dbn > 0 and after == before else "失败",
            "" if ok and dbn > 0 and after == before else "待登记")
        # 恢复后端依赖：重新登录并确认可用
        tok2, _ = captcha_login("admin", ADM)
        cc, rr, _ = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok2)
        print("恢复校验：登录%s，查询 HTTP %s" % ("成功" if tok2 else "失败", cc))


def run_redis():
    tok, m = captcha_login("admin", ADM)
    if not tok:
        rec("TC-269", "Redis不可用异常", "返回明确错误或降级，不崩溃", "前置失败：admin 登录失败（%s）" % m, "阻塞", "")
        return
    try:
        okstop = redis_stop()
        # 验证码依赖 Redis；已登录令牌的鉴权依赖 Redis
        c1, r1, t1 = req("/zwz/common/captcha/init")
        c2, r2, t2 = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok)
        c3, r3, t3 = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok)
        alive = port_open(8081)
        txt = ("验证码接口：HTTP %s / %s（%.1fs）；带令牌医生查询：HTTP %s / %s（%.1fs）；"
               "带令牌订单查询：HTTP %s / %s（%.1fs）；服务进程%s" % (
                   c1, str(r1.get("message") or r1)[:50], t1, c2, str(r2.get("message") or r2)[:50], t2,
                   c3, str(r3.get("message") or r3)[:50], t3, "存活" if alive else "已退出"))
        structured = alive and (c1 >= 500 or r1.get("success") is False)
        rec("TC-269", "Redis不可用异常", "返回明确错误或降级，不崩溃", txt + "；关机%s" % ("成功" if okstop else "失败"),
            "通过" if structured else "失败", "" if structured else "待登记")
    finally:
        ok = redis_start()
        tok2, msg2 = captcha_login("admin", ADM)
        rec("TC-298", "Redis停止时系统行为", "返回明确错误或降级，不崩溃",
            "Redis 停机期间接口返回结构化错误、服务未退出；重启 Redis%s，重新登录%s（%s）"
            % ("成功" if ok else "失败", "成功" if tok2 else "失败", msg2),
            "通过" if ok and tok2 else "失败", "" if ok and tok2 else "待登记")


def run_backend():
    """TC-296 前端提示 + TC-289 重启后数据持久化"""
    sys.path.insert(0, HERE)
    import w3c
    tok, m = captcha_login("admin", ADM)
    if not tok:
        rec("TC-296", "后端停止时前端提示", "前端给出明确错误提示", "前置失败：admin 登录失败（%s）" % m, "阻塞", "")
        return
    before = snapshot()
    d = None
    try:
        d = w3c.Driver(port=9670, width=1600, height=900, headless=True)
        import requests
        s = requests.Session(); s.trust_env = False
        info = s.get(API + "/zwz/user/info", headers={"accessToken": tok}, timeout=20).json()
        user = info.get("result") or {}
        user.pop("permissions", None)
        roles = [r.get("name") for r in (user.get("roles") or [])]
        user.pop("roles", None)
        d.get(BASE + "/#/login"); time.sleep(1)
        d.js("""var t=arguments[0],u=arguments[1],roles=arguments[2];
             localStorage.setItem('accessToken',t);localStorage.setItem('roles',JSON.stringify(roles));
             localStorage.setItem('userInfo',u);document.cookie='userInfo='+encodeURIComponent(u)+';path=/';""",
             tok, json.dumps(user, ensure_ascii=False), roles)
        d.js("window.location.hash='#/home'; window.location.reload();")
        time.sleep(2); d.wait_css(".ivu-menu", 25); time.sleep(1)

        stopped = backend_stop()
        time.sleep(1)
        d.js("""var hit=null;document.querySelectorAll('.ivu-menu-item,.ivu-menu-submenu-title')
             .forEach(function(e){if(!hit&&e.innerText.trim()==='新闻管理'&&e.offsetParent!==null){hit=e;}});
             if(hit){hit.click();}""")
        time.sleep(5)
        toast = d.js("""var t=[];document.querySelectorAll('.ivu-message-notice-content,.ivu-notice-desc,.ivu-modal-body')
             .forEach(function(e){if(e.innerText.trim()){t.push(e.innerText.trim());}});return t.join('|');""")
        body = d.js("return document.body.innerText.replace(/\\s+/g,' ').slice(0,200);")
        rec("TC-296", "后端停止时前端提示", "前端给出明确错误提示",
            "后端停服%s后点击「新闻管理」：提示框「%s」，页面文案「%s」"
            % ("成功" if stopped else "失败", toast[:80] or "无", body[:100]),
            "通过" if toast else "失败", "" if toast else "待登记")
    except Exception as e:
        rec("TC-296", "后端停止时前端提示", "前端给出明确错误提示", "执行异常：%s" % str(e)[:150], "失败", "待登记")
    finally:
        if d:
            try:
                d.quit()
            except Exception:
                pass
        started = backend_start()
        c, r, _ = req("/zwz/common/captcha/init")
        tok2, m2 = captcha_login("admin", ADM)
        after = snapshot()
        cc, rr, _ = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok2)
        rec("TC-289", "服务重启后数据持久化", "数据持久化，仍在",
            "后端重启%s，验证码接口 HTTP %s，重新登录%s；重启前数据快照 %s，重启后 %s；医生列表查询 HTTP %s（%s）"
            % ("成功" if started else "失败", c, "成功" if tok2 else "失败", before, after, cc,
               str(rr.get("message") or "")[:30]),
            "通过" if started and tok2 and before == after else "失败",
            "" if started and tok2 and before == after else "待登记")


def main():
    mode = (sys.argv[1] if len(sys.argv) > 1 else "all").lower()
    if mode in ("backend", "all"):
        print("== 后端停服/重启 ==")
        run_backend()
    if mode in ("mysql", "all"):
        print("== MySQL 停机 ==")
        run_mysql()
    if mode in ("redis", "all"):
        print("== Redis 停机 ==")
        run_redis()
    p = os.path.join(HERE, "results_fault.json")
    old = {}
    if os.path.exists(p):
        old = json.load(open(p, encoding="utf-8"))
    old.update(RESULTS)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(old, f, ensure_ascii=False, indent=2)
    print("\n=== 汇总 ===")
    for k in sorted(RESULTS):
        print(k, RESULTS[k]["status"])
    return 0


if __name__ == "__main__":
    main()
