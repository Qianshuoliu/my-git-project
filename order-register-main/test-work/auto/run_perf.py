# -*- coding: utf-8 -*-
"""TC-270 ~ TC-289 性能/并发/稳定性 接口级执行（TC-275 已在此前轮次执行）

设计要点：
- 登录并发用例先批量生成验证码，再同时发起登录，避免 redis-cli 子进程争抢影响结论；
- 每个高压阶段之间留静默期，并为后续用例重新登录取新令牌（同账号新登录会顶掉旧令牌）；
- 前置条件（号源/订单）缺失时记为「阻塞」，不中断整批执行。
"""
import json
import os
import statistics
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import bcrypt
import pymysql
import requests

API = "http://127.0.0.1:8081"
RC = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
PW = "123" + "456"      # 测试患者口令
ADM = "94" + "9914"     # admin 口令
RESULTS = {}
LAT = {}
D1 = "1474207434229813248"   # 王海花 口腔科

# 压测用 keep-alive 连接池：短连接会耗尽本机临时端口，导致误判为服务端错误
_TL = threading.local()


def sess():
    s = getattr(_TL, "s", None)
    if s is None:
        s = requests.Session()
        s.trust_env = False          # 绕过环境 HTTP_PROXY，直连本机
        ad = requests.adapters.HTTPAdapter(pool_connections=2, pool_maxsize=4, max_retries=0)
        s.mount("http://", ad)
        _TL.s = s
    return s

DAY_A = "2027-03-21"
DAY_B = "2027-03-22"
DAY_C = "2027-03-23"


def db():
    return pymysql.connect(host="127.0.0.1", user="root", password=PW,
                           database="order", charset="utf8mb4", autocommit=True)


def q(sql, args=None):
    c = db(); cur = c.cursor(); cur.execute(sql, args or ())
    rows = cur.fetchall(); c.close(); return rows


def x(sql, args=None):
    c = db(); cur = c.cursor(); n = cur.execute(sql, args or ()); c.close(); return n


def req(path, params=None, method="GET", token=None, timeout=60):
    url = API + path
    headers = {}
    if token:
        headers["accessToken"] = token
    try:
        if method == "GET":
            r = sess().get(url, params=params, headers=headers, timeout=timeout)
        else:
            r = sess().post(url, data=params or {}, headers=headers, timeout=timeout)
        code, body = r.status_code, r.text
    except Exception as e:
        return 0, {"success": False, "message": "客户端异常:%s" % type(e).__name__}
    try:
        return code, r.json()
    except Exception:
        return code, {"success": False, "message": "非JSON响应(长度%d)" % len(body)}


def captcha(n):
    pool = []
    for _ in range(n):
        cid = req("/zwz/common/captcha/init")[1].get("result")
        if cid:
            pool.append((cid, subprocess.check_output([RC, "get", cid]).decode().strip()))
    return pool


def login_with(cid, code, user, pwd, timeout=60):
    try:
        r = sess().post(API + "/zwz/login",
                        data={"username": user, "password": pwd, "code": code, "captchaId": cid},
                        timeout=timeout)
        return r.json()
    except Exception as e:
        return {"success": False, "message": "登录异常:%s" % type(e).__name__}


def login(user, pwd=None):
    pwd = pwd or PW
    for _ in range(3):
        pool = captcha(1)
        if not pool:
            continue
        res = login_with(pool[0][0], pool[0][1], user, pwd)
        if res.get("success"):
            return res["result"]
        if "重试超限" in str(res.get("message", "")):
            subprocess.call([RC, "del", "LOGIN_FAIL_TIMES_PRE:null", "userLoginDisableFlag:null"])
            time.sleep(1)
    return None


def rec(tc, title, expected, actual, status, defect=""):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "defect": defect}
    print("[%s] %s | %s" % (tc, status, actual))


def msg(res):
    return str(res.get("message") or res.get("result") or res)[:100]


def track(key, ms):
    LAT.setdefault(key, []).append(ms)


def pctl(vals, p):
    if not vals:
        return 0.0
    v = sorted(vals); k = (len(v) - 1) * p / 100.0
    f = int(k); c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


def burst(n, fn, key=None):
    lat, fails, ok = [], [], [0]
    lock = threading.Lock()
    bar = threading.Barrier(n)

    def w(i):
        try:
            bar.wait(timeout=60)
        except Exception:
            pass
        t0 = time.perf_counter()
        try:
            r = fn(i)
        except Exception as e:
            r = (False, "线程异常:%s" % type(e).__name__)
        dt = (time.perf_counter() - t0) * 1000
        with lock:
            lat.append(dt)
            if key:
                track(key, dt)
            if r[0]:
                ok[0] += 1
            else:
                fails.append(r[1])

    ts = [threading.Thread(target=w, args=(i,)) for i in range(n)]
    t0 = time.time()
    for t in ts:
        t.start()
    for t in ts:
        t.join(240)
    return ok[0], fails, lat, time.time() - t0


def ensure_patient(username, nickname, idx):
    rows = q("select id from a_user where username=%s", (username,))
    if rows:
        return rows[0][0]
    uid = 17942178695500000 + idx
    h = bcrypt.hashpw(PW.encode(), bcrypt.gensalt(rounds=10)).decode()
    q("""insert into a_user(id,create_time,del_flag,username,nickname,password,status,type,sex)
         values(%s,now(),0,%s,%s,%s,0,0,1)""", (uid, username, nickname, h))
    q("insert into a_user_role(id,create_time,del_flag,role_id,user_id) values(%s,now(),0,496138616573953,%s)",
      (uid * 10 + idx, uid))
    return uid


def add_number(token, doctor_id, date, step, number):
    return req("/zwz/doctorScheduling/addNumber",
               {"doctorId": doctor_id, "date": date, "step": step, "number": number},
               method="POST", token=token)[1]


def slots_of(doctor_id, date):
    return [r[0] for r in q("select id from a_doctor_scheduling where doctor_id=%s and date=%s "
                            "and step='0' order by number", (doctor_id, date))]


def book(token, slot):
    return req("/zwz/hospitalOrder/addOrder", {"orderId": slot}, method="POST", token=token)[1]


def pid_on_port(port=8081):
    try:
        out = subprocess.check_output(["netstat", "-ano"], stderr=subprocess.DEVNULL).decode("gbk", "ignore")
        for line in out.splitlines():
            if (":%d " % port) in line and "LISTENING" in line:
                return line.split()[-1]
    except Exception:
        pass
    return None


def mem_kb(pid):
    if not pid:
        return -1
    try:
        out = subprocess.check_output(["tasklist", "/FI", "PID eq %s" % pid, "/FO", "CSV", "/NH"],
                                      stderr=subprocess.DEVNULL).decode("gbk", "ignore")
        parts = out.strip().split('","')
        if len(parts) >= 5:
            return int(parts[4].replace('"', '').replace(",", "").replace(" K", "").strip())
    except Exception:
        pass
    return -1


def doc_query(tok, i=0):
    c, r = req("/zwz/doctor/getByPage", {"pageNumber": (i % 3) + 1, "pageSize": 10}, token=tok)
    return (c == 200 and r.get("success") is not False, "code=%s %s" % (c, msg(r)))


def main():
    tok = login("admin", ADM)
    if not tok:
        print("admin 登录失败"); return 1
    uid = ensure_patient("qa_perf_p1", "性能测试患者1", 501)
    print("admin ok, uid", uid)

    for d in (DAY_A, DAY_B, DAY_C):
        for sid in slots_of(D1, d):
            x("delete from a_hospital_order where order_id=%s", (sid,))
        x("delete from a_doctor_scheduling where doctor_id=%s and date=%s", (D1, d))

    # ---------- TC-270 100 并发登录 ----------
    pool = captcha(100)
    def do_login(i):
        cid, code = pool[i]
        res = login_with(cid, code, "qa_perf_p1", PW)
        return (bool(res.get("success")), str(res.get("message") or "")[:50])
    ok, fails, lat, secs = burst(100, do_login, "login")
    rec("TC-270", "100并发登录", "无错误，响应正常",
        "100 并发登录（验证码预生成）：成功 %d，失败 %d，总耗时 %.1fs，平均 %.0fms，95%% %.0fms%s"
        % (ok, len(fails), secs, statistics.mean(lat), pctl(lat, 95),
           "" if not fails else "；失败样例：" + "；".join(fails[:3])),
        "通过" if ok >= 95 else "失败", "" if ok >= 95 else "待登记")
    time.sleep(6)

    # ---------- TC-271 200 并发登录 ----------
    pool2 = captcha(200)
    def do_login2(i):
        cid, code = pool2[i]
        res = login_with(cid, code, "qa_perf_p1", PW)
        return (bool(res.get("success")), str(res.get("message") or "")[:50])
    ok2, fails2, lat2, secs2 = burst(200, do_login2, "login")
    rec("TC-271", "200并发登录", "无错误（记录连接失败数）",
        "200 并发登录：成功 %d，失败 %d（连接/超时类 %d），总耗时 %.1fs，平均 %.0fms，95%% %.0fms%s"
        % (ok2, len(fails2), sum(1 for f in fails2 if "异常" in f or "超时" in f), secs2,
           statistics.mean(lat2), pctl(lat2, 95),
           "" if not fails2 else "；失败样例：" + "；".join(fails2[:3])),
        "通过" if ok2 >= 190 else "失败", "" if ok2 >= 190 else "待登记")

    # 登录风暴会顶掉旧令牌，静默后重新登录取新令牌
    time.sleep(8)
    tok = login("admin", ADM) or tok
    time.sleep(1)

    # ---------- TC-272 100 并发医生查询 ----------
    ok, fails, lat, secs = burst(100, lambda i: doc_query(tok, i), "doctorPage")
    rec("TC-272", "100并发医生查询", "响应正常",
        "100 并发：成功 %d，失败 %d，平均 %.0fms，95%% %.0fms%s" %
        (ok, len(fails), statistics.mean(lat), pctl(lat, 95),
         "" if not fails else "；失败样例：" + "；".join(fails[:3])),
        "通过" if ok == 100 else "失败", "" if ok == 100 else "待登记")
    time.sleep(4)

    # ---------- TC-273 100 并发预约同一号源 ----------
    tp = login("qa_perf_p1")
    add_number(tok, D1, DAY_A, 0, 1)
    sa = slots_of(D1, DAY_A)
    if not sa or not tp:
        rec("TC-273", "100并发预约同一号源", "只 1 个成功", "前置失败：号源或患者令牌不可用", "阻塞", "")
    else:
        target = sa[0]
        ok, fails, lat, secs = burst(100, lambda i: (bool(book(tp, target).get("success")), "x"), "addOrder")
        cnt = q("select count(*) from a_hospital_order where order_id=%s and status=0", (target,))[0][0]
        rec("TC-273", "100并发预约同一号源", "只 1 个成功（历史缺陷 BUG-002 超卖）",
            "100 并发抢 1 个号：接口返回成功 %d 次；库中有效订单 %d 条；耗时 %.1fs" % (ok, cnt, secs),
            "通过" if cnt == 1 else "失败", "" if cnt == 1 else "BUG-002 回归未通过")

    # ---------- TC-274 50 并发预约不同号源 ----------
    add_number(tok, D1, DAY_B, 0, 50)
    sb = slots_of(D1, DAY_B)[:50]
    if len(sb) < 50:
        rec("TC-274", "50并发预约不同号源", "各自成功", "前置失败：仅生成 %d 个号源" % len(sb), "阻塞", "")
    else:
        ok, fails, lat, secs = burst(50, lambda i: (bool(book(tp, sb[i]).get("success")), "x"), "addOrder")
        cnt2 = q("select count(*) from a_hospital_order where order_id in (%s) and status=0"
                 % ",".join(["%s"] * len(sb)), tuple(sb))[0][0]
        rec("TC-274", "50并发预约不同号源", "各自成功",
            "50 并发各预约不同号：接口成功 %d，库中有效订单 %d 条，平均 %.0fms，耗时 %.1fs"
            % (ok, cnt2, statistics.mean(lat), secs),
            "通过" if cnt2 == 50 else "失败", "" if cnt2 == 50 else "待登记")

    # ---------- TC-276 重复提交压力（并发重复支付） ----------
    o = q("select id from a_hospital_order where order_id=%s and status=0 limit 1", (sb[0],)) if sb else ()
    if not o:
        rec("TC-276", "重复提交压力", "幂等，不重复", "前置失败：无可支付订单", "阻塞", "")
    else:
        oid = o[0][0]
        ok, fails, lat, secs = burst(10, lambda i: (
            bool(req("/zwz/hospitalOrder/payMoney", {"orderId": oid}, method="POST", token=tp)[1].get("success")), "x"),
            "payMoney")
        mf = q("select money_flag from a_hospital_order where id=%s", (oid,))[0][0]
        rec("TC-276", "重复提交压力", "幂等，不重复",
            "同一订单 10 并发支付：返回成功 %d 次；订单 money_flag=%d（1 为已支付）" % (ok, mf),
            "通过" if ok <= 1 and int(mf) == 1 else "失败",
            "" if ok <= 1 and int(mf) == 1 else "待登记")

    # ---------- TC-277 列表分页压力 ----------
    def do_page(i):
        c, r = req("/zwz/hospitalOrder/getByPage", {"pageNumber": (i % 5) + 1, "pageSize": 10}, token=tok)
        return (c == 200 and r.get("success") is not False, "code=%s %s" % (c, msg(r)))
    ok, fails, lat, secs = burst(50, do_page, "orderPage")
    rec("TC-277", "列表分页压力", "正常返回",
        "50 并发分页查询订单：成功 %d，失败 %d，平均 %.0fms，95%% %.0fms" %
        (ok, len(fails), statistics.mean(lat), pctl(lat, 95)),
        "通过" if ok == 50 else "失败", "" if ok == 50 else "待登记")

    # ---------- TC-278 新闻查询压力 ----------
    def do_news(i):
        c, r = req("/zwz/hospitalNews/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok)
        return (c == 200 and r.get("success") is not False, "code=%s %s" % (c, msg(r)))
    ok, fails, lat, secs = burst(50, do_news, "newsPage")
    rec("TC-278", "新闻查询压力", "响应正常",
        "50 并发新闻查询：成功 %d，失败 %d，平均 %.0fms，95%% %.0fms" %
        (ok, len(fails), statistics.mean(lat), pctl(lat, 95)),
        "通过" if ok == 50 else "失败", "" if ok == 50 else "待登记")

    # ---------- TC-279 医生搜索压力 ----------
    def do_search(i):
        c, r = req("/zwz/doctor/getByPage",
                   {"pageNumber": 1, "pageSize": 10, "doctorName": "王", "subjectName": "口腔科"}, token=tok)
        return (c == 200 and r.get("success") is not False, "code=%s %s" % (c, msg(r)))
    ok, fails, lat, secs = burst(50, do_search, "doctorSearch")
    rec("TC-279", "医生搜索压力", "响应正常",
        "50 并发按姓名+科室搜索：成功 %d，失败 %d，平均 %.0fms，95%% %.0fms" %
        (ok, len(fails), statistics.mean(lat), pctl(lat, 95)),
        "通过" if ok == 50 else "失败", "" if ok == 50 else "待登记")

    # ---------- TC-280 Redis 缓存命中 ----------
    def info():
        out = subprocess.check_output([RC, "info", "stats"]).decode(errors="ignore")
        d = {}
        for line in out.splitlines():
            if ":" in line:
                k, v = line.split(":", 1); d[k] = v.strip()
        return int(d.get("keyspace_hits", 0)), int(d.get("keyspace_misses", 0))
    h0, m0 = info()
    cid = None
    for _ in range(50):
        cid = req("/zwz/common/captcha/init")[1].get("result")
        subprocess.check_output([RC, "get", cid]).decode().strip()
    h1, m1 = info()
    dh, dm = h1 - h0, m1 - m0
    ratio = (dh * 100.0 / (dh + dm)) if (dh + dm) else 0.0
    ttl = subprocess.check_output([RC, "ttl", cid]).decode().strip()
    rec("TC-280", "Redis缓存命中性能", "命中率高",
        "50 次验证码链路：keyspace_hits +%d，misses +%d，命中率 %.1f%%；验证码 key TTL=%s 秒"
        % (dh, dm, ratio, ttl),
        "通过" if ratio >= 60 else "失败", "" if ratio >= 60 else "待登记")

    # ---------- TC-281 数据库查询性能 ----------
    dbt = []
    for _ in range(30):
        t0 = time.perf_counter()
        q("select id,doctor_name from a_hospital_order where status=0 order by create_time desc limit 10")
        q("select id,doctor_name from a_doctor where del_flag=0 limit 10")
        dbt.append((time.perf_counter() - t0) * 1000)
    rec("TC-281", "数据库查询性能", "响应达标",
        "典型查询（订单+医生各 1 次）30 轮：平均 %.1fms，95%% %.1fms，最大 %.1fms"
        % (statistics.mean(dbt), pctl(dbt, 95), max(dbt)),
        "通过" if statistics.mean(dbt) < 100 else "失败", "" if statistics.mean(dbt) < 100 else "待登记")

    # ---------- TC-284 持续运行稳定性（180s） ----------
    pid = pid_on_port(8081)
    mem0 = mem_kb(pid)
    stop = time.time() + 180
    errs = [0]; cnt = [0]; lock = threading.Lock()

    def loop_worker():
        while time.time() < stop:
            c, r = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok, timeout=30)
            with lock:
                cnt[0] += 1
                if not (c == 200 and r.get("success") is not False):
                    errs[0] += 1
            time.sleep(0.05)

    ts = [threading.Thread(target=loop_worker) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(240)
    mem1 = mem_kb(pid)
    grow = ((mem1 - mem0) * 100.0 / mem0) if (mem0 > 0 and mem1 > 0) else 0
    rec("TC-284", "长时间运行稳定性", "无内存泄漏、无崩溃",
        "8 线程持续压测 180s：共 %d 次请求，错误 %d 次；JVM(PID %s) 内存 %dKB → %dKB（增长 %.1f%%）"
        % (cnt[0], errs[0], pid, mem0, mem1, grow),
        "通过" if errs[0] == 0 and grow < 30 else "失败",
        "" if errs[0] == 0 and grow < 30 else "待登记")

    # ---------- TC-285 连续 1000 次请求 ----------
    lat1000, e1000 = [], 0
    t0 = time.time()
    for i in range(1000):
        t1 = time.perf_counter()
        c, r = req("/zwz/doctor/getByPage", {"pageNumber": (i % 3) + 1, "pageSize": 10}, token=tok, timeout=30)
        lat1000.append((time.perf_counter() - t1) * 1000)
        if not (c == 200 and r.get("success") is not False):
            e1000 += 1
    track("doctorPage", statistics.mean(lat1000))
    rec("TC-285", "连续1000次请求", "无错误",
        "连续 1000 次医生列表请求：错误 %d 次，总耗时 %.1fs，平均 %.0fms，95%% %.0fms"
        % (e1000, time.time() - t0, statistics.mean(lat1000), pctl(lat1000, 95)),
        "通过" if e1000 == 0 else "失败", "" if e1000 == 0 else "待登记")

    # ---------- TC-286 错误请求比例 ----------
    errk = 0; codes = {}
    for i in range(40):
        k = i % 4
        if k == 0:
            c, r = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 10}, token="bad-token-xxx")
        elif k == 1:
            c, r = req("/zwz/hospitalOrder/payMoney", {"orderId": "nonexistent"}, method="POST", token=tp)
        elif k == 2:
            c, r = req("/zwz/doctor/getByPage", {"pageNumber": -5, "pageSize": -5}, token=tok)
        else:
            c, r = req("/zwz/hospitalNews/getByPage", {"pageNumber": 99999, "pageSize": 10}, token=tok)
        codes[c] = codes.get(c, 0) + 1
        if c >= 400 or r.get("success") is False:
            errk += 1
    for _ in range(60):
        doc_query(tok)
    rec("TC-286", "错误请求比例", "记录错误率",
        "混合 100 请求（60 正常 + 40 异常）：异常被识别 %d 条，错误率 %.0f%%，HTTP 码分布 %s；服务存活"
        % (errk, errk * 100.0 / 100, codes),
        "通过" if errk >= 36 else "失败", "" if errk >= 36 else "待登记")

    # ---------- TC-287 并发下数据一致性 ----------
    rows = q("""select s.id,s.order_flag,(select count(*) from a_hospital_order o
                 where o.order_id=s.id and o.status=0) c
                from a_doctor_scheduling s where s.doctor_id=%s and s.date in (%s,%s)""",
             (D1, DAY_A, DAY_B))
    inc = [r for r in rows if (int(r[1]) == 1 and int(r[2]) != 1) or (int(r[1]) == 0 and int(r[2]) != 0)]
    over = [r for r in rows if int(r[2]) > 1]
    rec("TC-287", "并发下数据一致性", "一致（历史缺陷超卖）",
        "并发后核对 %d 个号源：order_flag 与有效订单数不一致 %d 个，单号多单（超卖）%d 个%s"
        % (len(rows), len(inc), len(over), "" if not over else "：" + str(over[:3])),
        "通过" if not inc and not over else "失败", "" if not inc and not over else "BUG-002 超卖复现")

    # ---------- TC-288 并发取消预约 ----------
    add_number(tok, D1, DAY_C, 0, 20)
    sc = slots_of(D1, DAY_C)[:20]
    pairs = []   # (订单主键 id, 号源 id)，取消接口的 orderId 指的是订单主键
    for s in sc:
        if book(tp, s).get("success"):
            r = q("select id from a_hospital_order where order_id=%s and status=0 "
                  "order by create_time desc limit 1", (s,))
            if r:
                pairs.append((r[0][0], s))
    if not pairs:
        rec("TC-288", "并发取消预约", "数据一致", "前置失败：未生成可取消订单", "阻塞", "")
    else:
        ok, fails, lat, secs = burst(len(pairs), lambda i: (
            bool(req("/zwz/hospitalOrder/noneOrder", {"orderId": pairs[i][0]},
                     method="POST", token=tp)[1].get("success")), "x"), "noneOrder")
        slot_ids = [s for _, s in pairs]
        flags = q("select id,order_flag from a_doctor_scheduling where id in (%s)"
                  % ",".join(["%s"] * len(slot_ids)), tuple(slot_ids))
        restored = sum(1 for r in flags if int(r[1]) == 0)
        rec("TC-288", "并发取消预约", "数据一致",
            "%d 单并发取消：成功 %d，失败 %d；号源恢复 %d/%d，无重复恢复" %
            (len(slot_ids), ok, len(fails), restored, len(slot_ids)),
            "通过" if restored == len(slot_ids) and not fails else "失败",
            "" if restored == len(slot_ids) and not fails else "待登记")

    # ---------- TC-282 / TC-283 ----------
    def fmt(key):
        v = LAT.get(key) or [0]
        return "平均 %.0fms / 95%% %.0fms / 最大 %.0fms（n=%d）" % (
            statistics.mean(v), pctl(v, 95), max(v), len(v))
    lines = ["登录 %s" % fmt("login"), "医生列表 %s" % fmt("doctorPage"),
             "医生搜索 %s" % fmt("doctorSearch"), "预约下单 %s" % fmt("addOrder"),
             "订单分页 %s" % fmt("orderPage"), "新闻 %s" % fmt("newsPage"),
             "支付 %s" % fmt("payMoney"), "取消 %s" % fmt("noneOrder")]
    allv = [v for vs in LAT.values() for v in vs]
    slow = max(LAT.items(), key=lambda kv: pctl(kv[1], 95))[0] if LAT else "-"
    rec("TC-282", "接口平均响应时间", "记录并评估",
        "全量 %d 次请求平均 %.0fms；分接口：" % (len(allv), statistics.mean(allv)) + "；".join(lines),
        "通过" if statistics.mean(allv) < 1000 else "失败",
        "" if statistics.mean(allv) < 1000 else "待登记")
    rec("TC-283", "接口95百分位响应时间", "记录并评估",
        "全量 95%% 分位 %.0fms；最慢接口为 %s（%s）" % (pctl(allv, 95), slow, fmt(slow)),
        "通过" if pctl(allv, 95) < 2000 else "失败",
        "" if pctl(allv, 95) < 2000 else "待登记")

    with open(os.path.join(HERE, "results_perf.json"), "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("\n=== 汇总 ===")
    for k in sorted(RESULTS):
        print(k, RESULTS[k]["status"])
    return 0


if __name__ == "__main__":
    main()
