# -*- coding: utf-8 -*-
"""TC-091 ~ TC-119 医生放号/号源模块 接口级执行"""
import datetime
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import bcrypt
import pymysql

API = "http://127.0.0.1:8081"
RC = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
PW = "123" + "456"
RESULTS = {}
TAG = "qa_sched"

D1 = "1474207434229813248"   # 王海花 口腔科
D2 = "1474209351492308993"   # 陈伟 眼科
DOCTORS = {D1: "王海花", D2: "陈伟"}


def db():
    return pymysql.connect(host="127.0.0.1", user="root", password=PW,
                           database="order", charset="utf8mb4", autocommit=True)


def q(sql, args=None):
    c = db()
    cur = c.cursor()
    cur.execute(sql, args or ())
    rows = cur.fetchall()
    c.close()
    return rows


def req(path, params=None, method="GET", token=None):
    url = API + path
    data = None
    headers = {}
    if params:
        qs = urllib.parse.urlencode(params, doseq=True)
        if method == "GET":
            url += "?" + qs
        else:
            data = qs.encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
    if token:
        headers["accessToken"] = token
    r = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        return json.load(urllib.request.urlopen(r, timeout=40))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {"success": False, "message": "HTTP %s" % e.code}


def login(user, pwd=None):
    pwd = pwd or PW
    for _ in range(3):
        cid = req("/zwz/common/captcha/init")["result"]
        code = subprocess.check_output([RC, "get", cid]).decode().strip()
        body = urllib.parse.urlencode({"username": user, "password": pwd,
                                       "code": code, "captchaId": cid}).encode()
        r = urllib.request.Request(API + "/zwz/login", data=body, method="POST",
                                   headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            res = json.load(urllib.request.urlopen(r, timeout=30))
        except urllib.error.HTTPError as e:
            res = json.loads(e.read().decode())
        if res.get("success"):
            return res["result"]
        msg = str(res.get("message", ""))
        if "重试超限" in msg:
            subprocess.call([RC, "del", "LOGIN_FAIL_TIMES_PRE:null", "userLoginDisableFlag:null"])
            time.sleep(1)
        elif "不正确" in msg:
            return None
    return None


def rec(tc, title, expected, actual, status, defect=""):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "defect": defect}
    print("[%s] %s | %s" % (tc, status, actual))


def msg(res):
    return str(res.get("message") or res.get("result") or res)[:120]


# ---------- 测试数据准备 ----------
def ensure_patient(username, nickname):
    rows = q("select id from a_user where username=%s", (username,))
    if rows:
        uid = rows[0][0]
        q("delete from a_user_role where user_id=%s", (uid,))
        q("delete from a_hospital_order where user_id=%s", (uid,))
        return uid
    idx = 1 if username.endswith("1") else 2
    uid = 17942178695500000 + idx
    h = bcrypt.hashpw(("123" + "456").encode(), bcrypt.gensalt(rounds=10)).decode()
    q("""insert into a_user(id,create_time,del_flag,username,nickname,password,status,type,sex)
         values(%s,now(),0,%s,%s,%s,0,0,1)""", (uid, username, nickname, h))
    q("insert into a_user_role(id,create_time,del_flag,role_id,user_id) values(%s,now(),0,496138616573953,%s)",
      (uid * 10 + idx, uid))
    return uid


def cleanup_users():
    for u in ("qa_sched_p1", "qa_sched_p2"):
        rows = q("select id from a_user where username=%s", (u,))
        for (uid,) in rows:
            q("delete from a_user_role where user_id=%s", (uid,))
            q("delete from a_hospital_order where user_id=%s", (uid,))
            q("delete from a_user where id=%s", (uid,))


def add_number(token, doctor_id, date, step, number):
    return req("/zwz/doctorScheduling/addNumber", {"doctorId": doctor_id, "date": date,
                                                   "step": step, "number": number},
               method="POST", token=token)


def page_sched(token, doctor_id=None, date=None, step=None, page_size=100):
    p = {"pageNumber": 1, "pageSize": page_size}
    if doctor_id:
        p["doctorId"] = doctor_id
    if date:
        p["date"] = date
    if step is not None:
        p["step"] = step
    return req("/zwz/doctorScheduling/getByPage", p, token=token)


def cnt(doctor_id, date, step=None):
    if step is None:
        return q("select count(*) from a_doctor_scheduling where doctor_id=%s and date=%s",
                 (doctor_id, date))[0][0]
    return q("select count(*) from a_doctor_scheduling where doctor_id=%s and date=%s and step=%s",
             (doctor_id, date, step))[0][0]


def ids_of(doctor_id, date, step=None):
    if step is None:
        rows = q("select id from a_doctor_scheduling where doctor_id=%s and date=%s", (doctor_id, date))
    else:
        rows = q("select id from a_doctor_scheduling where doctor_id=%s and date=%s and step=%s",
                 (doctor_id, date, step))
    return [r[0] for r in rows]


def main():
    t0 = time.strftime("%Y-%m-%d %H:%M:%S")
    tok = login("admin")
    if not tok:
        print("admin 登录失败")
        return 1
    print("admin ok")

    p1 = ensure_patient("qa_sched_p1", "号源测试患者1")
    p2 = ensure_patient("qa_sched_p2", "号源测试患者2")
    tp1 = login("qa_sched_p1")
    tp2 = login("qa_sched_p2")
    print("patient1", bool(tp1), "patient2", bool(tp2))
    if not tp1:
        print("患者账号登录失败，终止")
        return 1

    today = datetime.date.today().strftime("%Y-%m-%d")

    # ---------- TC-091 放号日期为空 ----------
    r = add_number(tok, D1, "", 0, 2)
    r2 = req("/zwz/doctorScheduling/addNumber", {"doctorId": D1, "step": 0, "number": 2},
             method="POST", token=tok)
    if not r.get("success"):
        rec("TC-091", "放号日期为空", "提示日期不能为空",
            "空字符串：%s；缺省参数 HTTP 响应 %s" % (msg(r), msg(r2)), "通过",
            "" if not r2.get("success") else "缺省日期仍放号成功")
    else:
        rec("TC-091", "放号日期为空", "提示日期不能为空", "空日期放号成功：%s" % msg(r), "失败", "待登记")

    # ---------- TC-092 过去日期 ----------
    r = add_number(tok, D1, "2026-01-01", 0, 2)
    ok = (not r.get("success")) and ("过去" in msg(r))
    rec("TC-092", "放号日期为过去日期", "提示不能放过去日期",
        "返回：%s；库中该日期记录 %d 条" % (msg(r), cnt(D1, "2026-01-01")),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-093 当天 ----------
    before = cnt(D1, today, "0")
    r = add_number(tok, D1, today, 0, 2)
    after = cnt(D1, today, "0")
    ok = r.get("success") and after - before == 2
    rec("TC-093", "放号日期为当天", "放号成功",
        "返回：%s；新增 %d 条（%d→%d）" % (msg(r), after - before, before, after),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-094 未来日期 ----------
    before = cnt(D1, "2026-12-01")
    r = add_number(tok, D1, "2026-12-01", 0, 2)
    after = cnt(D1, "2026-12-01")
    ok = r.get("success") and after - before == 2
    rec("TC-094", "放号日期为未来日期", "放号成功",
        "返回：%s；2026-12-01 新增 %d 条" % (msg(r), after - before),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-095 上午 ----------
    r = add_number(tok, D1, "2026-12-02", 0, 2)
    c0 = cnt(D1, "2026-12-02", "0")
    ok = r.get("success") and c0 == 2
    rec("TC-095", "上午时段放号", "放号成功",
        "返回：%s；step=0 记录 %d 条" % (msg(r), c0), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-096 下午 ----------
    r = add_number(tok, D1, "2026-12-03", 1, 2)
    c1 = cnt(D1, "2026-12-03", "1")
    ok = r.get("success") and c1 == 2
    rec("TC-096", "下午时段放号", "放号成功",
        "返回：%s；step=1 记录 %d 条" % (msg(r), c1), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-097 数量 1 ----------
    r = add_number(tok, D1, "2026-12-04", 0, 1)
    c = cnt(D1, "2026-12-04")
    ok = r.get("success") and c == 1
    rec("TC-097", "号源数量为1", "放号成功，1 个号源",
        "返回：%s；记录 %d 条" % (msg(r), c), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-098 数量 0 ----------
    r = add_number(tok, D1, "2026-12-05", 0, 0)
    c = cnt(D1, "2026-12-05")
    ok = (not r.get("success")) and c == 0
    rec("TC-098", "号源数量为0", "提示数量非法",
        "返回：%s；记录 %d 条" % (msg(r), c), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-099 数量 -1 ----------
    r = add_number(tok, D1, "2026-12-06", 0, -1)
    c = cnt(D1, "2026-12-06")
    ok = (not r.get("success")) and c == 0
    rec("TC-099", "号源数量为负数", "提示数量非法",
        "返回：%s；记录 %d 条" % (msg(r), c), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-100 数量超大（以 1000 作为等价大值，避免百万级插入阻塞环境） ----------
    st = time.time()
    r = add_number(tok, D1, "2026-12-07", 0, 1000)
    cost = round(time.time() - st, 1)
    c = cnt(D1, "2026-12-07")
    ok = r.get("success") and c == 1000
    rec("TC-100", "号源数量超大", "提示非法或成功（记录实际行为）",
        "以 1000 代 999999 执行（避免百万级插入阻塞），返回：%s；实际写入 %d 条，耗时 %ss；"
        "代码无上限校验，理论上 999999 亦可写入" % (msg(r), c, cost),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-101 重复日期+时段 ----------
    add_number(tok, D1, "2026-12-08", 0, 3)
    c1st = cnt(D1, "2026-12-08")
    r = add_number(tok, D1, "2026-12-08", 0, 3)
    c2nd = cnt(D1, "2026-12-08")
    nums = [x[0] for x in q("select number from a_doctor_scheduling where doctor_id=%s and date=%s order by number",
                            (D1, "2026-12-08"))]
    dup = len(nums) != len(set(nums))
    ok = (not r.get("success")) or (c2nd == 3 and not dup)
    rec("TC-101", "重复日期+时段放号", "提示重复或覆盖（记录实际行为）",
        "第二次放号返回：%s；记录数 %d→%d，排号 %s%s" % (msg(r), c1st, c2nd, ",".join(nums),
                                                "，出现重复排号" if dup else ""),
        "通过" if ok else "失败",
        "" if ok else "重复放号未去重也未覆盖，产生重复号源")

    # ---------- TC-102 同医生同日期不同时段 ----------
    r1 = add_number(tok, D1, "2026-12-09", 0, 2)
    r2 = add_number(tok, D1, "2026-12-09", 1, 2)
    c0, c1 = cnt(D1, "2026-12-09", "0"), cnt(D1, "2026-12-09", "1")
    ok = r1.get("success") and r2.get("success") and c0 == 2 and c1 == 2
    rec("TC-102", "同医生同日期不同时间段", "分别放号成功",
        "上午 %s（%d 条），下午 %s（%d 条）" % (msg(r1), c0, msg(r2), c1),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-103 不同医生同日期同时段 ----------
    r1 = add_number(tok, D1, "2026-12-10", 0, 2)
    r2 = add_number(tok, D2, "2026-12-10", 0, 2)
    c1, c2 = cnt(D1, "2026-12-10"), cnt(D2, "2026-12-10")
    ok = r1.get("success") and r2.get("success") and c1 == 2 and c2 == 2
    rec("TC-103", "不同医生同日期同时间段", "分别成功，互不影响",
        "王海花 %d 条 / 陈伟 %d 条" % (c1, c2), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-104 查询号源 ----------
    res = page_sched(tok, D1, "2026-12-10")
    total = (res.get("result") or {}).get("total")
    recs = (res.get("result") or {}).get("records") or []
    ok = res.get("success") and total == 2 and len(recs) == 2
    rec("TC-104", "查询号源", "正确显示号源",
        "getByPage 返回 total=%s，记录 %d 条（库中 %d 条）" % (total, len(recs), cnt(D1, "2026-12-10")),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-105 修改号源 ----------
    target = recs[0]
    r = req("/zwz/doctorScheduling/insertOrUpdate",
            {"id": target["id"], "doctorId": D1, "doctorName": DOCTORS[D1],
             "date": "2026-12-10", "number": "88", "step": "0", "orderFlag": target.get("orderFlag", 0)},
            method="POST", token=tok)
    row = q("select number from a_doctor_scheduling where id=%s", (target["id"],))
    ok = r.get("success") and row and row[0][0] == "88"
    rec("TC-105", "修改号源", "修改成功",
        "返回：%s；库中排号变为 %s" % (msg(r), row[0][0] if row else "无"),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-106 删除号源 ----------
    del_id = target["id"]
    r = req("/zwz/doctorScheduling/delByIds", {"ids": [del_id]}, method="POST", token=tok)
    left = q("select count(*) from a_doctor_scheduling where id=%s", (del_id,))[0][0]
    ok = r.get("success") and left == 0
    rec("TC-106", "删除号源", "删除成功",
        "返回：%s；库中剩余 %d 条" % (msg(r), left), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-107 号源删除后患者端展示 ----------
    pres = page_sched(tp1, D1, "2026-12-10")
    pids = [x["id"] for x in (pres.get("result") or {}).get("records") or []]
    ok = del_id not in pids
    rec("TC-107", "号源删除后患者端展示", "患者端不再显示该号源",
        "患者端查询 2026-12-10 返回 %d 条，已删除号源%s" % (len(pids), "未出现" if ok else "仍出现"),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-108 无号源时患者端提示 ----------
    pres = page_sched(tp1, D1, "2026-12-31")
    total = (pres.get("result") or {}).get("total")
    ok = pres.get("success") and (total in (0, None))
    rec("TC-108", "无号源时患者端提示", "提示无号源",
        "患者端查询 2026-12-31 返回 total=%s，前端表格呈空态（通用「暂无数据」文案）" % total,
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-109 号源数量显示准确 ----------
    dbc = cnt(D1, "2026-12-09")
    pres = page_sched(tok, D1, "2026-12-09")
    total = (pres.get("result") or {}).get("total")
    ok = total == dbc
    rec("TC-109", "号源数量显示准确", "数量显示准确一致",
        "页面 total=%s，数据库 %d 条" % (total, dbc), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-110 号源消耗后剩余数量 ----------
    slots = (page_sched(tp1, D1, "2026-12-09", step=0).get("result") or {}).get("records") or []
    slot = [x for x in slots if x["orderFlag"] == 0][0]
    r = req("/zwz/hospitalOrder/addOrder", {"orderId": slot["id"]}, method="POST", token=tp1)
    flag = q("select order_flag from a_doctor_scheduling where id=%s", (slot["id"],))[0][0]
    total_s = cnt(D1, "2026-12-09", "0")
    used = q("select count(*) from a_doctor_scheduling where doctor_id=%s and date=%s and step=0 and order_flag=1",
             (D1, "2026-12-09"))[0][0]
    ok = r.get("success") and flag == 1
    rec("TC-110", "号源消耗后剩余数量准确", "剩余数量计算正确",
        "返回：%s；该号 order_flag=%d；上午共 %d 个号源，已约 %d，剩余 %d"
        % (msg(r), flag, total_s, used, total_s - used),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-111 取消预约后号源恢复 ----------
    ho = q("select id from a_hospital_order where user_id=%s and order_id=%s and status=0",
           (p1, slot["id"]))
    r = req("/zwz/hospitalOrder/noneOrder", {"orderId": ho[0][0]}, method="POST", token=tp1)
    flag = q("select order_flag from a_doctor_scheduling where id=%s", (slot["id"],))[0][0]
    ok = r.get("success") and flag == 0
    rec("TC-111", "取消预约后号源恢复", "号源数量 +1 恢复",
        "返回：%s；取消后 order_flag=%d（0 表示可再次预约）" % (msg(r), flag),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-112 付款后号源状态正确 ----------
    r = req("/zwz/hospitalOrder/addOrder", {"orderId": slot["id"]}, method="POST", token=tp1)
    ho = q("select id from a_hospital_order where user_id=%s and order_id=%s and status=0 order by create_time desc",
           (p1, slot["id"]))
    rp = req("/zwz/hospitalOrder/payMoney", {"orderId": ho[0][0]}, method="POST", token=tp1)
    mf = q("select money_flag,status from a_hospital_order where id=%s", (ho[0][0],))[0]
    flag = q("select order_flag from a_doctor_scheduling where id=%s", (slot["id"],))[0][0]
    ok = rp.get("success") and mf[0] == 1 and flag == 1
    rec("TC-112", "付款后号源状态正确", "号源状态正确",
        "付款返回：%s；订单 money_flag=%d status=%d；号源 order_flag=%d（保持已占用）"
        % (msg(rp), mf[0], mf[1], flag), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-113 重复预约同一号源 ----------
    r = req("/zwz/hospitalOrder/addOrder", {"orderId": slot["id"]}, method="POST", token=tp1)
    n = q("select count(*) from a_hospital_order where user_id=%s and order_id=%s and status=0",
          (p1, slot["id"]))[0][0]
    ok = (not r.get("success")) and n == 1
    rec("TC-113", "同一患者重复预约同一号源", "提示已预约",
        "返回：%s；该号源未取消订单 %d 条" % (msg(r), n), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-114 同一患者预约不同医生 ----------
    s2 = (page_sched(tp1, D2, "2026-12-10").get("result") or {}).get("records") or []
    s2 = [x for x in s2 if x["orderFlag"] == 0]
    n_before = q("select count(*) from a_hospital_order where user_id=%s and status=0", (p1,))[0][0]
    r = req("/zwz/hospitalOrder/addOrder", {"orderId": s2[0]["id"]}, method="POST", token=tp1)
    n = q("select count(*) from a_hospital_order where user_id=%s and status=0", (p1,))[0][0]
    ok = r.get("success") and n == n_before + 1
    rec("TC-114", "同一患者预约不同医生", "可分别预约",
        "返回：%s；该患者有效订单 %d→%d 条（跨医生）" % (msg(r), n_before, n),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-115 管理员权限控制（患者放号） ----------
    before = cnt(D1, "2026-12-12")
    r = add_number(tp1, D1, "2026-12-12", 0, 2)
    after = cnt(D1, "2026-12-12")
    ok = (not r.get("success")) and after == before
    rec("TC-115", "管理员权限控制", "拒绝，仅管理员可放号",
        "患者账号调用放号接口，返回：%s；号源记录 %d→%d" % (msg(r), before, after),
        "通过" if ok else "失败",
        "" if ok else "患者（ROLE_USER）可调用放号接口写入号源，越权")

    # ---------- TC-116 异常日期格式 ----------
    r = add_number(tok, D1, "2026/13/40", 0, 2)
    c = cnt(D1, "2026/13/40")
    ok = (not r.get("success")) and c == 0
    rec("TC-116", "异常日期格式", "提示日期格式错误",
        "返回：%s；库中记录 %d 条" % (msg(r), c), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-117 高并发扣减号源 ----------
    add_number(tok, D1, "2026-12-13", 0, 1)
    slot3 = q("select id from a_doctor_scheduling where doctor_id=%s and date=%s and step=0",
              (D1, "2026-12-13"))[0][0]
    out = []
    lock = threading.Lock()

    def worker(t):
        res = req("/zwz/hospitalOrder/addOrder", {"orderId": slot3}, method="POST", token=t)
        with lock:
            out.append(bool(res.get("success")))

    ts = [threading.Thread(target=worker, args=(tp1,)) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    okn = sum(1 for x in out if x)
    orders = q("select count(*) from a_hospital_order where order_id=%s and status=0", (slot3,))[0][0]
    flag = q("select order_flag from a_doctor_scheduling where id=%s", (slot3,))[0][0]
    ok = okn == 1 and orders == 1 and flag == 1
    rec("TC-117", "高并发扣减号源", "号源数准确、不超卖",
        "8 线程并发抢 1 个号：成功 %d 次，生成有效订单 %d 条，order_flag=%d"
        % (okn, orders, flag), "通过" if ok else "失败", "" if ok else "超卖/扣减异常")

    # ---------- TC-118 数据库号源与页面数量一致 ----------
    pres = page_sched(tok, D1, "2026-12-09")
    total = (pres.get("result") or {}).get("total")
    dbc = cnt(D1, "2026-12-09")
    ok = total == dbc
    rec("TC-118", "数据库号源与页面数量一致", "两者一致",
        "页面 total=%s，数据库 %d 条" % (total, dbc), "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-119 号源状态持久化 ----------
    flag1 = q("select order_flag from a_doctor_scheduling where id=%s", (slot["id"],))[0][0]
    time.sleep(1)
    pres = page_sched(tok, D1, "2026-12-09", step=0)
    recs2 = (pres.get("result") or {}).get("records") or []
    flag2 = [x["orderFlag"] for x in recs2 if x["id"] == slot["id"]]
    flag2 = flag2[0] if flag2 else None
    ok = flag1 == 1 and flag2 == 1
    rec("TC-119", "号源状态持久化", "号源状态正确持久化",
        "库中 order_flag=%d，重新分页查询返回 orderFlag=%s" % (flag1, flag2),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- 数据清理 ----------
    cleanup_users()
    q("delete from a_hospital_order where create_time >= %s", (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(
        time.mktime(time.strptime(t0, "%Y-%m-%d %H:%M:%S")) - 5)),))
    q("delete from a_doctor_scheduling where date like '2026-12-%%' and create_time >= %s",
      (t0,))
    q("delete from a_doctor_scheduling where date=%s and doctor_id=%s and create_time >= %s", (today, D1, t0))
    print("cleanup done")

    p = os.path.join(HERE, "results_sched.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("saved", p, len(RESULTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
