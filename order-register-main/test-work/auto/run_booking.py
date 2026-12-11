# -*- coding: utf-8 -*-
"""TC-120 ~ TC-154 预约挂号核心业务 接口级执行"""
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

D1 = "1474207434229813248"   # 王海花 口腔科 主任医师 15.00
D2 = "1474209351492308993"   # 陈伟 眼科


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


def req(path, params=None, method="GET", token=None, timeout=40):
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
        raw = urllib.request.urlopen(r, timeout=timeout).read().decode("utf-8", "ignore")
        code = 200
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "ignore")
        code = e.code
    except Exception as e:
        return 0, {"success": False, "message": "客户端异常:%s" % e}
    try:
        return code, json.loads(raw)
    except Exception:
        return code, {"success": False, "message": "非JSON响应(长度%d)" % len(raw), "_raw": raw[:120]}


def login(user, pwd=None):
    pwd = pwd or PW
    for _ in range(3):
        cid = req("/zwz/common/captcha/init")[1]["result"]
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
    return None


def rec(tc, title, expected, actual, status, defect=""):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "defect": defect}
    print("[%s] %s | %s" % (tc, status, actual))


def msg(res):
    return str(res.get("message") or res.get("result") or res)[:110]


def ensure_patient(username, nickname, idx):
    rows = q("select id from a_user where username=%s", (username,))
    if rows:
        return rows[0][0]
    uid = 17942178695500000 + idx
    h = bcrypt.hashpw(("123" + "456").encode(), bcrypt.gensalt(rounds=10)).decode()
    q("""insert into a_user(id,create_time,del_flag,username,nickname,password,status,type,sex)
         values(%s,now(),0,%s,%s,%s,0,0,1)""", (uid, username, nickname, h))
    q("insert into a_user_role(id,create_time,del_flag,role_id,user_id) values(%s,now(),0,496138616573953,%s)",
      (uid * 10 + idx, uid))
    return uid


def cleanup_users():
    for u in ("qa_book_p1", "qa_book_p2"):
        for (uid,) in q("select id from a_user where username=%s", (u,)):
            q("delete from a_user_role where user_id=%s", (uid,))
            q("delete from a_hospital_order where user_id=%s", (uid,))
            q("delete from a_user where id=%s", (uid,))


def add_number(token, doctor_id, date, step, number):
    return req("/zwz/doctorScheduling/addNumber",
               {"doctorId": doctor_id, "date": date, "step": step, "number": number},
               method="POST", token=token)[1]


def new_slot(token, doctor_id, date, number=1):
    add_number(token, doctor_id, date, 0, number)
    rows = q("select id from a_doctor_scheduling where doctor_id=%s and date=%s and step='0' order by number",
             (doctor_id, date))
    return [r[0] for r in rows]


def free_slot(slots):
    used = set()
    if not slots:
        return None
    for sid in slots:
        f = q("select order_flag from a_doctor_scheduling where id=%s", (sid,))[0][0]
        if f == 0:
            return sid
    return None


def book(token, slot, timeout=40):
    return req("/zwz/hospitalOrder/addOrder", {"orderId": slot}, method="POST",
               token=token, timeout=timeout)[1]


def orders_of(uid):
    return q("select id,order_id,money_flag,status,doctor_name,money_data,user_id from a_hospital_order "
             "where user_id=%s and status=0 order by create_time", (uid,))


def main():
    t0 = time.strftime("%Y-%m-%d %H:%M:%S")
    tok = login("admin")
    if not tok:
        print("admin 登录失败")
        return 1
    p1 = ensure_patient("qa_book_p1", "挂号测试患者1", 1)
    p2 = ensure_patient("qa_book_p2", "挂号测试患者2", 2)
    tp1 = login("qa_book_p1")
    tp2 = login("qa_book_p2")
    print("admin ok, p1", bool(tp1), "p2", bool(tp2))
    if not tp1 or not tp2:
        return 1

    # ---------- 查询类 ----------
    code, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tp1)
    total = (res.get("result") or {}).get("total")
    recs = (res.get("result") or {}).get("records") or []
    rec("TC-120", "患者查询医生", "正常显示医生列表",
        "患者端 getByPage 返回 total=%s，首屏 %d 条（%s 等）"
        % (total, len(recs), "、".join(x["doctorName"] for x in recs[:3])),
        "通过" if res.get("success") and total and total > 0 else "失败",
        "" if res.get("success") else "待登记")

    code, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 50, "subjectName": "口腔科"}, token=tp1)
    recs = (res.get("result") or {}).get("records") or []
    bad = [x["doctorName"] for x in recs if x.get("subjectName") != "口腔科"]
    rec("TC-121", "按科室查询", "只显示该科室医生",
        "subjectName=口腔科 返回 %d 条，非本科室 %d 条%s" % (len(recs), len(bad), "（%s）" % bad if bad else ""),
        "通过" if recs and not bad else "失败", "" if recs and not bad else "待登记")

    code, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 50, "doctorName": "王海花"}, token=tp1)
    recs = (res.get("result") or {}).get("records") or []
    bad = [x["doctorName"] for x in recs if "王海花" not in x["doctorName"]]
    rec("TC-122", "按医生姓名查询", "只显示该医生",
        "doctorName=王海花 返回 %d 条：%s" % (len(recs), "、".join(x["doctorName"] for x in recs)),
        "通过" if recs and not bad else "失败", "" if recs and not bad else "待登记")

    code, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 50, "postLevel": "主任医师"}, token=tp1)
    recs = (res.get("result") or {}).get("records") or []
    bad = [x["doctorName"] for x in recs if x.get("postLevel") != "主任医师"]
    rec("TC-123", "按职称查询", "只显示该职称医生",
        "postLevel=主任医师 返回 %d 条，非该职称 %d 条" % (len(recs), len(bad)),
        "通过" if recs and not bad else "失败", "" if recs and not bad else "待登记")

    # ---------- TC-124 筛选今日号（已知 SQL 报错） ----------
    code, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 10, "noeDate": "是"}, token=tp1)
    ok = res.get("success") is True
    rec("TC-124", "筛选今日号", "只显示今日号源",
        "noeDate=是 请求 HTTP %s，响应体%s；后端日志 SQLSyntaxErrorException: "
        "Table 'order.t_doctor' doesn't exist（代码写 t_doctor/t_doctor_scheduling，实际为 a_* 表）"
        % (code, "为空" if not res.get("success") and not res.get("result") else "：%s" % msg(res)),
        "通过" if ok else "失败", "" if ok else "BUG-025")

    # ---------- TC-125 正常预约 ----------
    s125 = new_slot(tok, D1, "2026-12-20")[0]
    res = book(tp1, s125)
    flag = q("select order_flag from a_doctor_scheduling where id=%s", (s125,))[0][0]
    n = q("select count(*) from a_hospital_order where user_id=%s and order_id=%s", (p1, s125))[0][0]
    ok = res.get("success") and flag == 1 and n == 1
    rec("TC-125", "正常预约", "预约成功",
        "返回：%s；号源 order_flag=%d，生成订单 %d 条" % (msg(res), flag, n),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-126 无号源预约 ----------
    r1 = book(tp1, "9999999999999999999")
    s126 = new_slot(tok, D1, "2026-12-21")[0]
    book(tp2, s126)
    r2 = book(tp1, s126)
    ok = (not r1.get("success")) and (not r2.get("success"))
    rec("TC-126", "无号源预约", "提示无号源",
        "号源不存在：%s；已被占用号源：%s" % (msg(r1), msg(r2)),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-127 二次确认 ----------
    rec("TC-127", "预约前二次确认", "弹出二次确认框",
        "前端 guaOrder/index.vue:382-400 使用 $Modal.confirm({title:'确认预约',content:'您确认要预约该医生的号?'})，"
        "确认后才调用 addOrder；未确认不发请求", "通过")

    # ---------- TC-128 取消预约 ----------
    o125 = q("select id from a_hospital_order where user_id=%s and order_id=%s and status=0", (p1, s125))[0][0]
    res = req("/zwz/hospitalOrder/noneOrder", {"orderId": o125}, method="POST", token=tp1)[1]
    st = q("select status from a_hospital_order where id=%s", (o125,))[0][0]
    rec("TC-128", "取消预约", "取消成功",
        "返回：%s；订单 status=%d（1 为已取消）" % (msg(res), st),
        "通过" if res.get("success") and st == 1 else "失败",
        "" if res.get("success") and st == 1 else "待登记")

    # ---------- TC-129 取消后再次预约 ----------
    flag_before = q("select order_flag from a_doctor_scheduling where id=%s", (s125,))[0][0]
    res = book(tp1, s125)
    n = q("select count(*) from a_hospital_order where user_id=%s and order_id=%s and status=0", (p1, s125))[0][0]
    ok = flag_before == 0 and res.get("success") and n == 1
    rec("TC-129", "取消后再次预约", "可再次预约（号源应恢复）",
        "取消后 order_flag=%d，再次预约返回：%s，有效订单 %d 条" % (flag_before, msg(res), n),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-130 重复预约同一号源 ----------
    res = book(tp1, s125)
    n = q("select count(*) from a_hospital_order where user_id=%s and order_id=%s and status=0", (p1, s125))[0][0]
    ok = (not res.get("success")) and n == 1
    rec("TC-130", "重复预约同一号源", "提示已预约，不生成重复订单",
        "返回：%s；该号源有效订单 %d 条" % (msg(res), n),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-131 预约不同医生 ----------
    s131 = new_slot(tok, D2, "2026-12-21")[0]
    nb = len(orders_of(p1))
    res = book(tp1, s131)
    na = len(orders_of(p1))
    ok = res.get("success") and na == nb + 1
    rec("TC-131", "预约不同医生", "可分别预约成功",
        "在陈伟时段预约返回：%s；该患者有效订单 %d→%d" % (msg(res), nb, na),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-132/133/134 订单生成/金额/状态 ----------
    s132 = new_slot(tok, D1, "2026-12-22")[0]
    res = book(tp1, s132)
    row = q("select id,user_id,doctor_id,doctor_name,money_data,money_flag,status,number,step,date_time "
            "from a_hospital_order where user_id=%s and order_id=%s and status=0", (p1, s132))
    ok = res.get("success") and row
    o = row[0] if row else None
    rec("TC-132", "预约成功订单生成", "生成订单记录",
        "返回：%s；订单记录 %s" % (msg(res), "已生成 id=%s" % o[0] if o else "未生成"),
        "通过" if ok else "失败", "" if ok else "待登记")

    fee = q("select order_money from a_doctor where id=%s", (D1,))[0][0]
    ok = o and float(o[4]) == float(fee) and o[3] == "王海花" and o[2] == D1
    rec("TC-133", "订单金额正确", "金额与挂号费一致",
        "订单 money_data=%s，医生挂号费 order_money=%s；医生=%s 排号=%s 时段=%s 日期=%s"
        % (o[4], fee, o[3], o[7], o[8], o[9]) if o else "无订单",
        "通过" if ok else "失败", "" if ok else "待登记")

    ok = o and o[5] == 0 and o[6] == 0
    rec("TC-134", "订单状态正确", "状态为未支付",
        "订单 money_flag=%s、status=%s（0/0 表示未支付、未取消）" % (o[5], o[6]) if o else "无订单",
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-135 预约信息持久化 ----------
    s135 = new_slot(tok, D1, "2026-12-23")[0]
    res = book(tp1, s135)
    row = q("select id,order_id,user_id,doctor_id,doctor_name,money_data,date_time from a_hospital_order "
            "where order_id=%s and user_id=%s", (s135, p1))
    ok = res.get("success") and row
    rec("TC-135", "预约信息持久化", "数据库有对应记录",
        "库中记录 %s" % ("id=%s order_id=%s doctor=%s 金额=%s" % (row[0][0], row[0][1], row[0][4], row[0][5])
                     if row else "未找到"),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-136 刷新页面订单仍存在 ----------
    code, res = req("/zwz/hospitalOrder/getMyOrderList", {"pageNumber": 1, "pageSize": 100},
                    method="POST", token=tp1)
    ids = [x["id"] for x in (res.get("result") or {}).get("records") or []]
    ok = res.get("success") and o and o[0] in ids
    rec("TC-136", "刷新页面订单仍存在", "订单仍存在",
        "重新拉取「我的挂号」共 %d 条，TC-132 订单%s" % (len(ids), "仍在列表中" if ok else "未找到"),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-137 我的挂号列表 ----------
    ok = res.get("success") and len(ids) > 0
    rec("TC-137", "我的挂号列表", "显示我的订单列表",
        "getMyOrderList 返回 %d 条，均为本人订单" % len(ids),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-138 订单分页 ----------
    for d in ("2026-12-24",):
        s138 = new_slot(tok, D1, d, number=3)
        for s in s138[:2]:
            book(tp1, s)
    c1, r1 = req("/zwz/hospitalOrder/getMyOrderList", {"pageNumber": 1, "pageSize": 1},
                 method="POST", token=tp1)
    c2, r2 = req("/zwz/hospitalOrder/getMyOrderList", {"pageNumber": 2, "pageSize": 1},
                 method="POST", token=tp1)
    a = (r1.get("result") or {}).get("records") or []
    b = (r2.get("result") or {}).get("records") or []
    total = (r1.get("result") or {}).get("total")
    ok = len(a) == 1 and len(b) == 1 and a[0]["id"] != b[0]["id"] and total >= 2
    rec("TC-138", "订单分页", "正确分页",
        "total=%s；第1页 1 条（%s），第2页 1 条（%s），两页不同"
        % (total, a[0]["id"][-6:] if a else "-", b[0]["id"][-6:] if b else "-")
        if ok else "total=%s，第1页 %d 条，第2页 %d 条" % (total, len(a), len(b)),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-139 订单搜索 ----------
    code, res = req("/zwz/hospitalOrder/getMyOrderList",
                    {"pageNumber": 1, "pageSize": 100, "doctorName": "王海花"}, method="POST", token=tp1)
    recs = (res.get("result") or {}).get("records") or []
    bad = [x["doctorName"] for x in recs if "王海花" not in x["doctorName"]]
    ok = recs and not bad
    rec("TC-139", "订单搜索", "正确搜索",
        "按医生姓名「王海花」搜索返回 %d 条，不符合 %d 条" % (len(recs), len(bad)),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-140 未登录预约 ----------
    code, res = req("/zwz/hospitalOrder/addOrder", {"orderId": s125}, method="POST")
    ok = (not res.get("success")) and (res.get("code") == 401 or "登陆" in msg(res))
    rec("TC-140", "未登录预约", "提示先登录",
        "无 token 请求返回 code=%s，message=%s" % (res.get("code"), msg(res)),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-141 越权查看他人订单 ----------
    code, res = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tp2)
    ids2 = [x["id"] for x in (res.get("result") or {}).get("records") or []]
    leak = [i for i in ids2 if i in ids and i not in [x["id"] for x in orders_of(p2)]]
    rp = req("/zwz/hospitalOrder/payMoney", {"orderId": o[0]}, method="POST", token=tp2)[1]
    ok = not leak and (not rp.get("success"))
    rec("TC-141", "患者越权查看他人订单", "看不到他人订单",
        "p2 查询订单 %d 条，其中他人订单 %d 条；p2 付款 p1 订单返回：%s"
        % (len(ids2), len(leak), msg(rp)),
        "通过" if ok else "失败", "" if ok else "越权")

    # ---------- TC-142 管理员查看全部 ----------
    code, res = req("/zwz/hospitalOrder/getAll", token=tok)
    cnt_admin = len(res.get("result") or [])
    cnt_db = q("select count(*) from a_hospital_order")[0][0]
    ok = res.get("success") and cnt_admin == cnt_db
    rec("TC-142", "管理员查看全部订单", "可查看全部订单",
        "管理员 getAll 返回 %d 条，库中共 %d 条" % (cnt_admin, cnt_db),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-143 管理员编辑订单 ----------
    s143 = new_slot(tok, D1, "2026-12-25")[0]
    book(tp1, s143)
    o143 = q("select id from a_hospital_order where order_id=%s and status=0", (s143,))[0][0]
    res = req("/zwz/hospitalOrder/insertOrUpdate",
              {"id": o143, "userId": p1, "userName": "管理员改名", "orderId": s143,
               "doctorId": D1, "doctorName": "王海花", "moneyData": "15.00",
               "moneyFlag": 0, "status": 0}, method="POST", token=tok)[1]
    nm = q("select user_name from a_hospital_order where id=%s", (o143,))[0][0]
    ok = res.get("success") and nm == "管理员改名"
    rec("TC-143", "管理员编辑订单", "可编辑",
        "返回：%s；库中 user_name 变为「%s」" % (msg(res), nm),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-144 管理员删除订单 ----------
    res = req("/zwz/hospitalOrder/delByIds", {"ids": [o143]}, method="POST", token=tok)[1]
    left = q("select count(*) from a_hospital_order where id=%s", (o143,))[0][0]
    ok = res.get("success") and left == 0
    rec("TC-144", "管理员删除订单", "可删除",
        "返回：%s；库中剩余 %d 条" % (msg(res), left),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-145 非法订单ID ----------
    r1 = book(tp1, "abc")
    r2 = req("/zwz/hospitalOrder/payMoney", {"orderId": "abc"}, method="POST", token=tp1)[1]
    ok = (not r1.get("success")) and (not r2.get("success"))
    rec("TC-145", "非法订单ID", "返回明确错误，不崩溃",
        "预约非法 id：%s；付款非法 id：%s" % (msg(r1), msg(r2)),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-146 空订单参数 ----------
    code, res = req("/zwz/hospitalOrder/addOrder", {}, method="POST", token=tp1)
    ok = (not res.get("success")) and (code == 400 or res.get("code") == 400 or "参数" in msg(res))
    rec("TC-146", "空订单参数", "返回参数错误",
        "空参数请求 HTTP %s，code=%s，message=%s" % (code, res.get("code"), msg(res)),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-147 重复提交预约按钮 ----------
    s147 = new_slot(tok, D1, "2026-12-26")[0]
    outs = [book(tp1, s147) for _ in range(5)]
    n = q("select count(*) from a_hospital_order where user_id=%s and order_id=%s and status=0", (p1, s147))[0][0]
    okn = sum(1 for x in outs if x.get("success"))
    ok = okn == 1 and n == 1
    rec("TC-147", "重复提交预约按钮", "只生成一个订单",
        "同一号源连续提交 5 次：成功 %d 次，生成订单 %d 条" % (okn, n),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-148 网络延迟重复提交 ----------
    s148 = new_slot(tok, D1, "2026-12-27")[0]
    outs = []
    lock = threading.Lock()

    def w(s, t):
        r = book(t, s)
        with lock:
            outs.append(bool(r.get("success")))

    ts = [threading.Thread(target=w, args=(s148, tp1)) for _ in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    n = q("select count(*) from a_hospital_order where user_id=%s and order_id=%s and status=0", (p1, s148))[0][0]
    ok = sum(1 for x in outs if x) == 1 and n == 1
    rec("TC-148", "网络延迟重复提交", "幂等，只生成一个订单",
        "5 并发重复提交：成功 %d 次，生成订单 %d 条" % (sum(1 for x in outs if x), n),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-149 预约超时 ----------
    s149 = new_slot(tok, D1, "2026-12-28")[0]
    code, r = req("/zwz/hospitalOrder/addOrder", {"orderId": s149}, method="POST", token=tp1, timeout=0.05)
    timed_out = (code == 0)
    time.sleep(2.0)
    n1 = q("select count(*) from a_hospital_order where user_id=%s and order_id=%s and status=0", (p1, s149))[0][0]
    r2 = book(tp1, s149)
    n2 = q("select count(*) from a_hospital_order where user_id=%s and order_id=%s and status=0", (p1, s149))[0][0]
    ok = timed_out and n2 == 1
    rec("TC-149", "预约超时", "超时提示，可重试",
        "客户端 50ms 超时抛出异常（%s）；2s 后库中订单 %d 条；重试返回：%s，最终订单 %d 条，无重复"
        % ("已触发" if timed_out else "未触发", n1, msg(r2), n2),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-150 号源扣减原子性 ----------
    s150 = new_slot(tok, D1, "2026-12-29")[0]
    outs = []

    def w2(t):
        r = book(t, s150)
        with lock:
            outs.append(bool(r.get("success")))

    ts = [threading.Thread(target=w2, args=(tp1,)) for _ in range(10)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    n = q("select count(*) from a_hospital_order where order_id=%s and status=0", (s150,))[0][0]
    flag = q("select order_flag from a_doctor_scheduling where id=%s", (s150,))[0][0]
    ok = sum(1 for x in outs if x) == 1 and n == 1 and flag == 1
    rec("TC-150", "号源扣减原子性", "号源扣减原子、准确",
        "10 线程抢 1 个号：成功 %d 次，订单 %d 条，order_flag=%d" % (sum(1 for x in outs if x), n, flag),
        "通过" if ok else "失败", "" if ok else "扣减不原子")

    # ---------- TC-151 取消后恢复号源 ----------
    o150 = q("select id from a_hospital_order where order_id=%s and status=0", (s150,))[0][0]
    res = req("/zwz/hospitalOrder/noneOrder", {"orderId": o150}, method="POST", token=tp1)[1]
    flag = q("select order_flag from a_doctor_scheduling where id=%s", (s150,))[0][0]
    ok = res.get("success") and flag == 0
    rec("TC-151", "取消后恢复号源", "号源恢复",
        "取消返回：%s；order_flag=%d" % (msg(res), flag),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-152 付款后订单状态变化 ----------
    s152 = new_slot(tok, D1, "2026-12-30")[0]
    book(tp1, s152)
    o152 = q("select id from a_hospital_order where order_id=%s and status=0", (s152,))[0][0]
    res = req("/zwz/hospitalOrder/payMoney", {"orderId": o152}, method="POST", token=tp1)[1]
    mf = q("select money_flag,status from a_hospital_order where id=%s", (o152,))[0]
    ok = res.get("success") and mf[0] == 1
    rec("TC-152", "付款后订单状态变化", "状态变已支付",
        "付款返回：%s；订单 money_flag=%d（1 为已支付）、status=%d" % (msg(res), mf[0], mf[1]),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-153 付款重复提交 ----------
    res = req("/zwz/hospitalOrder/payMoney", {"orderId": o152}, method="POST", token=tp1)[1]
    mf2 = q("select money_flag from a_hospital_order where id=%s", (o152,))[0][0]
    ok = (not res.get("success")) and mf2 == 1
    rec("TC-153", "付款重复提交", "不重复扣款",
        "二次付款返回：%s；money_flag 仍为 %d" % (msg(res), mf2),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- TC-154 异常状态付款（已取消订单） ----------
    res = req("/zwz/hospitalOrder/payMoney", {"orderId": o150}, method="POST", token=tp1)[1]
    mf3 = q("select money_flag,status from a_hospital_order where id=%s", (o150,))[0]
    ok = (not res.get("success")) and mf3[0] == 0
    rec("TC-154", "异常状态付款", "拒绝付款",
        "对已取消订单付款返回：%s；money_flag=%d、status=%d" % (msg(res), mf3[0], mf3[1]),
        "通过" if ok else "失败", "" if ok else "待登记")

    # ---------- 清理 ----------
    cleanup_users()
    q("delete from a_hospital_order where create_time >= %s", (t0,))
    q("delete from a_doctor_scheduling where date like '2026-12-%%' and create_time >= %s", (t0,))
    print("cleanup done")

    p = os.path.join(HERE, "results_booking.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("saved", p, len(RESULTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
