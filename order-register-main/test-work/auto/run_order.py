# -*- coding: utf-8 -*-
"""TC-155 ~ TC-174 订单/支付/取消 接口级执行"""
import json
import os
import subprocess
import sys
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
D1 = "1474207434229813248"
D2 = "1474209351492308993"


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
    if params is not None:
        qs = urllib.parse.urlencode(params, doseq=True)
        if method == "GET":
            url += ("&" if "?" in url else "?") + qs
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
        return 0, {"success": False, "message": "客户端异常:%s" % type(e).__name__}
    try:
        return code, json.loads(raw)
    except Exception:
        return code, {"success": False, "message": "非JSON响应(长度%d)" % len(raw)}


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
        if "重试超限" in str(res.get("message", "")):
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
    uid = 17942178695500100 + idx
    h = bcrypt.hashpw(("123" + "456").encode(), bcrypt.gensalt(rounds=10)).decode()
    q("""insert into a_user(id,create_time,del_flag,username,nickname,password,status,type,sex)
         values(%s,now(),0,%s,%s,%s,0,0,1)""", (uid, username, nickname, h))
    q("insert into a_user_role(id,create_time,del_flag,role_id,user_id) values(%s,now(),0,496138616573953,%s)",
      (uid * 10 + idx, uid))
    return uid


def cleanup_users():
    for u in ("qa_ord_p1", "qa_ord_p2"):
        for (uid,) in q("select id from a_user where username=%s", (u,)):
            q("delete from a_user_role where user_id=%s", (uid,))
            q("delete from a_hospital_order where user_id=%s", (uid,))
            q("delete from a_user where id=%s", (uid,))


def new_slot(token, date):
    req("/zwz/doctorScheduling/addNumber",
        {"doctorId": D1, "date": date, "step": 0, "number": 1}, method="POST", token=token)
    rows = q("select id from a_doctor_scheduling where doctor_id=%s and date=%s", (D1, date))
    return rows[0][0] if rows else None


def book(token, slot):
    return req("/zwz/hospitalOrder/addOrder", {"orderId": slot}, method="POST", token=token)[1]


def pay(token, oid):
    return req("/zwz/hospitalOrder/payMoney", {"orderId": oid}, method="POST", token=token)[1]


def cancel(token, oid):
    return req("/zwz/hospitalOrder/noneOrder", {"orderId": oid}, method="POST", token=token)[1]


def order_id_of(p1, slot):
    rows = q("select id from a_hospital_order where user_id=%s and order_id=%s and status=0", (p1, slot))
    return rows[0][0] if rows else None


def main():
    t0 = time.strftime("%Y-%m-%d %H:%M:%S")
    tok = login("admin")
    p1 = ensure_patient("qa_ord_p1", "订单测试患者1", 1)
    p2 = ensure_patient("qa_ord_p2", "订单测试患者2", 2)
    tp1, tp2 = login("qa_ord_p1"), login("qa_ord_p2")
    print("admin/p1/p2:", bool(tok), bool(tp1), bool(tp2))
    if not (tok and tp1 and tp2):
        return 1

    s1 = new_slot(tok, "2026-12-20")
    book(tp1, s1)
    o1 = order_id_of(p1, s1)

    # TC-155 未支付订单展示
    row = q("select money_flag,status from a_hospital_order where id=%s", (o1,))[0]
    rec("TC-155", "未支付订单展示", "状态显示未支付",
        "新订单 money_flag=%d、status=%d；前端「付款」按钮仅在 moneyFlag=0 且 status=0 时显示"
        % (row[0], row[1]), "通过" if row[0] == 0 and row[1] == 0 else "失败")

    # TC-156 正常模拟付款
    res = pay(tp1, o1)
    mf = q("select money_flag from a_hospital_order where id=%s", (o1,))[0][0]
    rec("TC-156", "正常模拟付款", "付款成功",
        "返回：%s；money_flag=%d" % (msg(res), mf),
        "通过" if res.get("success") and mf == 1 else "失败")

    # TC-157 付款二次确认
    rec("TC-157", "付款二次确认", "弹出二次确认框",
        "前端 myOrder/index.vue:432-448 使用 $Modal.confirm({title:'确认付款'})，确认后才调用 payMoney", "通过")

    # TC-158 付款后状态更新
    row = q("select money_flag,status from a_hospital_order where id=%s", (o1,))[0]
    rec("TC-158", "付款后状态更新", "状态更新为已支付",
        "库中 money_flag=%d、status=%d；前端按 moneyFlag 渲染「已支付」" % (row[0], row[1]),
        "通过" if row[0] == 1 else "失败")

    # TC-159 重复付款
    res = pay(tp1, o1)
    mf = q("select money_flag from a_hospital_order where id=%s", (o1,))[0][0]
    ok = (not res.get("success")) and mf == 1
    rec("TC-159", "重复付款", "提示已支付",
        "二次付款返回：%s；money_flag 仍为 %d" % (msg(res), mf),
        "通过" if ok else "失败", "" if ok else "待登记")

    # TC-160 取消未付款订单
    s2 = new_slot(tok, "2026-12-21")
    book(tp1, s2)
    o2 = order_id_of(p1, s2)
    res = cancel(tp1, o2)
    st = q("select status from a_hospital_order where id=%s", (o2,))[0][0]
    rec("TC-160", "取消未付款订单", "取消成功",
        "返回：%s；status=%d" % (msg(res), st),
        "通过" if res.get("success") and st == 1 else "失败")

    # TC-161 取消已付款订单（患者）
    res = cancel(tp1, o1)
    st = q("select status,money_flag from a_hospital_order where id=%s", (o1,))[0]
    ok = (not res.get("success")) and st[0] == 0 and st[1] == 1
    rec("TC-161", "取消已付款订单", "提示需退款或拒绝",
        "患者取消已付款订单返回：%s；订单 status=%d、money_flag=%d（未被取消）" % (msg(res), st[0], st[1]),
        "通过" if ok else "失败", "" if ok else "待登记")

    # TC-162 非法订单状态取消
    res = cancel(tp1, o2)
    st = q("select status from a_hospital_order where id=%s", (o2,))[0][0]
    ok = (not res.get("success")) and st == 1
    rec("TC-162", "非法订单状态取消", "拒绝操作",
        "对已取消订单再次取消返回：%s；status 仍为 %d" % (msg(res), st),
        "通过" if ok else "失败", "" if ok else "待登记")

    # TC-163 管理员查看订单
    res = req("/zwz/hospitalOrder/getAll", token=tok)[1]
    cnt_admin = len(res.get("result") or [])
    cnt_db = q("select count(*) from a_hospital_order")[0][0]
    rec("TC-163", "管理员查看订单", "可查看全部订单",
        "管理员 getAll 返回 %d 条，库中 %d 条" % (cnt_admin, cnt_db),
        "通过" if res.get("success") and cnt_admin == cnt_db else "失败")

    # TC-164 订单分页
    c1, r1 = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 1, "pageSize": 1}, token=tok)
    c2, r2 = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 2, "pageSize": 1}, token=tok)
    a = (r1.get("result") or {}).get("records") or []
    b = (r2.get("result") or {}).get("records") or []
    total = (r1.get("result") or {}).get("total")
    ok = len(a) == 1 and len(b) == 1 and a[0]["id"] != b[0]["id"]
    rec("TC-164", "订单分页", "正确分页",
        "total=%s，第1页 1 条、第2页 1 条且记录不同" % total if ok
        else "total=%s，第1页 %d 条，第2页 %d 条" % (total, len(a), len(b)),
        "通过" if ok else "失败")

    # TC-165 订单详情字段完整
    cols = ["id", "user_id", "user_name", "doctor_id", "doctor_name",
            "order_id", "number", "step", "date_time", "money_data", "money_flag", "status"]
    d = q("select %s from a_hospital_order where id=%s" % (",".join(cols), o1))[0]
    missing = [c for c, v in zip(cols, d) if v in (None, "")]
    rec("TC-165", "订单详情字段完整", "字段完整",
        "订单 %s 共 12 个关键字段，缺失 %d 个%s" % (o1[-6:], len(missing), "：%s" % missing if missing else ""),
        "通过" if not missing else "失败")

    # TC-166 订单金额准确
    fee = float(q("select order_money from a_doctor where id=%s", (D1,))[0][0])
    money = float(d[9])
    rec("TC-166", "订单金额准确", "金额准确",
        "订单 money_data=%.2f，医生挂号费=%.2f，一致=%s" % (money, fee, money == fee),
        "通过" if money == fee else "失败")

    # TC-167 患者只能查看自己的订单
    res = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tp2)[1]
    recs = (res.get("result") or {}).get("records") or []
    other = [x["id"] for x in recs if x.get("userId") != p2]
    rec("TC-167", "患者只能查看自己的订单", "只显示自己的订单",
        "p2 查询返回 %d 条，非本人订单 %d 条" % (len(recs), len(other)),
        "通过" if not other else "失败", "" if not other else "越权")

    # TC-168 管理员订单修改
    s3 = new_slot(tok, "2026-12-22")
    book(tp1, s3)
    o3 = order_id_of(p1, s3)
    res = req("/zwz/hospitalOrder/insertOrUpdate",
              {"id": o3, "userId": p1, "userName": "订单改名", "orderId": s3,
               "doctorId": D1, "doctorName": "王海花", "moneyData": "20.00",
               "moneyFlag": 0, "status": 0}, method="POST", token=tok)[1]
    nm = q("select user_name,money_data from a_hospital_order where id=%s", (o3,))[0]
    ok = res.get("success") and nm[0] == "订单改名" and float(nm[1]) == 20.0
    rec("TC-168", "管理员订单修改", "可修改",
        "返回：%s；库中 user_name=「%s」、money_data=%s" % (msg(res), nm[0], nm[1]),
        "通过" if ok else "失败")

    # TC-169 删除订单
    res = req("/zwz/hospitalOrder/delByIds", {"ids": [o3]}, method="POST", token=tok)[1]
    left = q("select count(*) from a_hospital_order where id=%s", (o3,))[0][0]
    rec("TC-169", "删除订单", "删除成功",
        "返回：%s；库中剩余 %d 条" % (msg(res), left),
        "通过" if res.get("success") and left == 0 else "失败")

    # TC-170 删除后不可查询
    res = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tok)[1]
    ids = [x["id"] for x in (res.get("result") or {}).get("records") or []]
    res2 = req("/zwz/hospitalOrder/getMyOrderList", {"pageNumber": 1, "pageSize": 100},
               method="POST", token=tp1)[1]
    ids2 = [x["id"] for x in (res2.get("result") or {}).get("records") or []]
    ok = o3 not in ids and o3 not in ids2
    rec("TC-170", "删除后不可查询", "查不到该订单",
        "管理员列表%s、患者「我的挂号」%s 该订单" % ("不含" if o3 not in ids else "仍含",
                                    "不含" if o3 not in ids2 else "仍含"),
        "通过" if ok else "失败")

    # TC-171 异常订单ID
    r1 = pay(tp1, "abc")
    r2 = cancel(tp1, "abc")
    ok = (not r1.get("success")) and (not r2.get("success"))
    rec("TC-171", "异常订单ID", "返回明确错误",
        "付款：%s；取消：%s" % (msg(r1), msg(r2)),
        "通过" if ok else "失败")

    # TC-172 空订单ID
    code, res = req("/zwz/hospitalOrder/payMoney", {}, method="POST", token=tp1)
    ok = code == 400 or res.get("code") == 400
    rec("TC-172", "空订单ID", "返回参数错误",
        "空参数请求 HTTP %s，code=%s，message=%s" % (code, res.get("code"), msg(res)[:60]),
        "通过" if ok else "失败")

    # TC-173 订单状态边界
    s4 = new_slot(tok, "2026-12-23")
    book(tp1, s4)
    o4 = order_id_of(p1, s4)
    res = req("/zwz/hospitalOrder/insertOrUpdate",
              {"id": o4, "userId": p1, "userName": "边界状态测试", "orderId": s4,
               "doctorId": D1, "doctorName": "王海花", "moneyData": "15.00",
               "moneyFlag": 9, "status": 9}, method="POST", token=tok)[1]
    row = q("select money_flag,status from a_hospital_order where id=%s", (o4,))[0]
    accepted = row[0] == 9 or row[1] == 9
    rec("TC-173", "订单状态边界", "拒绝非法状态",
        "提交 moneyFlag=9、status=9 返回：%s；库中 money_flag=%d、status=%d%s"
        % (msg(res), row[0], row[1], "（非法状态已写入）" if accepted else "（被拒绝/未生效）"),
        "通过" if not accepted else "失败",
        "" if not accepted else "非法状态值可直接写入订单表，无枚举/范围校验")
    # 还原并删除
    req("/zwz/hospitalOrder/delByIds", {"ids": [o4]}, method="POST", token=tok)

    # TC-174 数据库订单状态一致
    res = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tok)[1]
    recs = (res.get("result") or {}).get("records") or []
    bad = []
    for x in recs:
        r = q("select money_flag,status from a_hospital_order where id=%s", (x["id"],))
        if not r or r[0][0] != x["moneyFlag"] or r[0][1] != x["status"]:
            bad.append(x["id"])
    rec("TC-174", "数据库订单状态一致", "数据库与页面状态一致",
        "比对 %d 条订单，页面与库中状态不一致 %d 条" % (len(recs), len(bad)),
        "通过" if not bad else "失败")

    cleanup_users()
    q("delete from a_hospital_order where create_time >= %s", (t0,))
    q("delete from a_doctor_scheduling where date like '2026-12-%%' and create_time >= %s", (t0,))
    print("cleanup done")

    p = os.path.join(HERE, "results_order.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("saved", p, len(RESULTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
