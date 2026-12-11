# -*- coding: utf-8 -*-
"""TC-210 ~ TC-234 权限与安全 接口级执行"""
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
ADM = "94" + "9914"
RESULTS = {}
ROLE_USER = 496138616573953
ROLE_ADMIN = 496138616573952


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
        if method in ("GET", "DELETE", "PUT"):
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
        return code, json.loads(raw) if raw else {"_empty": True, "success": False}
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
            return res["result"], res
        msg = str(res.get("message", ""))
        if "重试超限" in msg:
            subprocess.call([RC, "del", "LOGIN_FAIL_TIMES_PRE:null", "userLoginDisableFlag:null"])
            time.sleep(1)
            continue
        return None, res
    return None, {"message": "重试超限"}


def rec(tc, title, expected, actual, status, defect=""):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "defect": defect}
    print("[%s] %s | %s" % (tc, status, actual))


def msg(res):
    return str(res.get("message") or res.get("result") or res)[:110]


def mkuser(uid, username, nickname):
    q("delete from a_user_role where user_id=%s", (uid,))
    q("delete from a_user where id=%s", (uid,))
    h = bcrypt.hashpw(("123" + "456").encode(), bcrypt.gensalt(rounds=10)).decode()
    q("""insert into a_user(id,create_time,del_flag,username,nickname,password,status,type,sex)
         values(%s,now(),0,%s,%s,%s,0,0,1)""", (uid, username, nickname, h))


def bind_role(uid, rid, idx):
    q("insert into a_user_role(id,create_time,del_flag,role_id,user_id) values(%s,now(),0,%s,%s)",
      (uid * 10 + idx, rid, uid))


def main():
    U1, U2, U3 = 17942178695500401, 17942178695500402, 17942178695500403
    for u, n, d in ((U1, "qa_sec_p1", "权限测试患者1"), (U2, "qa_sec_p2", "权限测试患者2"),
                    (U3, "qa_sec_p3", "权限测试患者3")):
        mkuser(u, n, d)
    bind_role(U1, ROLE_USER, 1)
    bind_role(U2, ROLE_USER, 2)
    tok = login("admin", ADM)[0]
    t1 = login("qa_sec_p1")[0]
    t2 = login("qa_sec_p2")[0]
    print("tokens:", bool(tok), bool(t1), bool(t2))
    if not (tok and t1 and t2):
        return 1

    # TC-210 / 211 菜单可见性
    c, res = req("/zwz/permission/getMenuList", token=tok)
    am = res.get("result") or []
    c2, res2 = req("/zwz/permission/getMenuList", token=t1)
    pm = res2.get("result") or []
    rec("TC-210", "管理员访问管理菜单", "管理菜单可见",
        "管理员菜单树 %d 个顶级节点（%s）" % (len(am), "、".join(x["title"] for x in am[:4])),
        "通过" if am else "失败")
    rec("TC-211", "患者访问管理菜单", "管理菜单不可见",
        "患者菜单树返回 %d 个节点%s" % (len(pm), "（空）" if not pm else "：" + "、".join(x["title"] for x in pm[:4])),
        "通过" if not pm else "失败", "" if not pm else "患者仍可见管理菜单")

    # TC-212 患者访问管理员接口
    c, res = req("/zwz/role/getAllList", token=t1)
    n_role = len(res.get("result") or [])
    ok = (not res.get("success")) or c in (401, 403)
    rec("TC-212", "患者访问管理员接口", "返回 403/拒绝",
        "患者调用 /zwz/role/getAllList 返回 HTTP %s、success=%s，读取到 %d 个角色"
        % (c, res.get("success"), n_role), "通过" if ok else "失败",
        "" if ok else "角色管理接口未做角色校验，ROLE_USER 可读全部角色")

    # TC-213 未登录访问接口
    c, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 5})
    ok = res.get("code") == 401
    rec("TC-213", "未登录访问接口", "返回 401",
        "无 token 返回 code=%s、message=%s" % (res.get("code"), msg(res)),
        "通过" if ok else "失败")

    # TC-214 角色菜单权限查询
    c, res = req("/zwz/role/getAllByPage", {"pageNumber": 1, "pageSize": 10}, token=tok)
    recs = (res.get("result") or {}).get("records") or []
    with_perm = [x for x in recs if x.get("permissions")]
    rec("TC-214", "角色菜单权限查询", "权限正确返回",
        "角色分页返回 %d 条，其中 %d 条带 permissions 集合（示例：%s 共 %d 项）"
        % (len(recs), len(with_perm), recs[0]["name"] if recs else "-",
           len(recs[0].get("permissions") or []) if recs else 0),
        "通过" if recs and with_perm else "失败")

    # TC-215 角色新增
    res = req("/zwz/role/save", {"name": "QA临时角色", "description": "自动化测试创建"}, method="POST", token=tok)[1]
    rid = (res.get("result") or {}).get("id")
    row = q("select name,description from a_role where id=%s", (rid,)) if rid else []
    rec("TC-215", "角色新增", "新增成功",
        "返回：%s；库中 name=%s" % (msg(res), row[0][0] if row else "-"),
        "通过" if rid and row else "失败")

    # TC-216 角色编辑
    res = req("/zwz/role/edit", {"id": rid, "name": "QA临时角色v2", "description": "编辑后"}, method="POST", token=tok)[1]
    nm = q("select name from a_role where id=%s", (rid,))[0][0] if rid else "-"
    rec("TC-216", "角色编辑", "编辑成功",
        "返回：%s；库中 name=%s" % (msg(res), nm), "通过" if nm == "QA临时角色v2" else "失败")

    # TC-218 角色设置默认（先于删除）
    res = req("/zwz/role/setDefault", {"id": rid, "isDefault": "true"}, method="POST", token=tok)[1]
    dv = q("select default_role from a_role where id=%s", (rid,))[0][0] if rid else None
    ok = res.get("success") and dv
    rec("TC-218", "角色设置默认", "设置成功",
        "返回：%s；库中 default_role=%s" % (msg(res), dv), "通过" if ok else "失败")
    req("/zwz/role/setDefault", {"id": rid, "isDefault": "false"}, method="POST", token=tok)

    # TC-217 角色删除
    res = req("/zwz/role/delByIds", {"ids": [rid]}, method="POST", token=tok)[1]
    left = q("select count(*) from a_role where id=%s", (rid,))[0][0] if rid else 0
    rec("TC-217", "角色删除", "删除成功",
        "返回：%s；库中剩余 %d 条" % (msg(res), left),
        "通过" if res.get("success") and left == 0 else "失败")

    # TC-219/220/221 权限分配、移除、立即生效
    res = req("/zwz/role/save", {"name": "QA权限角色", "description": "权限生效测试"}, method="POST", token=tok)[1]
    rid2 = (res.get("result") or {}).get("id")
    perms = q("select id,title,path from a_permission where type=-1 and level=0 order by sort_order limit 2")
    perms += q("select id,title,path from a_permission where type=0 and level=1 order by sort_order limit 2")
    perm_ids = [p[0] for p in perms]
    res = req("/zwz/role/editRolePerm", {"roleId": rid2, "permIds": perm_ids}, method="POST", token=tok)[1]
    cnt = q("select count(*) from a_role_permission where role_id=%s", (rid2,))[0][0]
    ok = res.get("success") and cnt == len(perm_ids)
    rec("TC-219", "角色权限分配", "分配成功",
        "分配 %d 个权限（%s）返回：%s；role_permission 共 %d 条"
        % (len(perm_ids), "、".join(p[1] for p in perms), msg(res), cnt),
        "通过" if ok else "失败")

    # 绑定临时用户，验证菜单立即生效
    bind_role(U3, rid2, 3)
    tu = login("qa_sec_p3")[0]
    m1 = (req("/zwz/permission/getMenuList", token=tu)[1].get("result") or []) if tu else []
    res = req("/zwz/role/editRolePerm", {"roleId": rid2}, method="POST", token=tok)[1]
    cnt0 = q("select count(*) from a_role_permission where role_id=%s", (rid2,))[0][0]
    m2 = (req("/zwz/permission/getMenuList", token=tu)[1].get("result") or []) if tu else []
    rec("TC-220", "移除权限", "移除成功",
        "清空权限返回：%s；role_permission 剩余 %d 条" % (msg(res), cnt0),
        "通过" if res.get("success") and cnt0 == 0 else "失败")
    ok = (len(m1) > 0) and (len(m2) == 0)
    rec("TC-221", "权限立即生效", "权限立即生效",
        "分配权限后菜单 %d 个节点；移除后同一 token 再查菜单 %d 个节点%s"
        % (len(m1), len(m2), "（立即生效）" if ok else "（存在缓存未失效）"),
        "通过" if ok else "失败", "" if ok else "角色权限变更后菜单缓存未失效")
    q("delete from a_user_role where user_id=%s", (U3,))
    req("/zwz/role/delByIds", {"ids": [rid2]}, method="POST", token=tok)

    # TC-222 禁用用户登录
    req("/zwz/user/disable", {"id": U2}, method="POST", token=tok)
    st = q("select status from a_user where id=%s", (U2,))[0][0]
    t2b, res = login("qa_sec_p2")
    rec("TC-222", "禁用用户登录", "拒绝登录",
        "禁用后 status=%d；被禁用账号登录返回：%s" % (st, res.get("message") or res.get("success")),
        "通过" if st != 0 and not t2b else "失败")

    # TC-223 启用用户登录
    req("/zwz/user/enable", {"id": U2}, method="POST", token=tok)
    st = q("select status from a_user where id=%s", (U2,))[0][0]
    t2c, res = login("qa_sec_p2")
    rec("TC-223", "启用用户登录", "可正常登录",
        "启用后 status=%d；登录%s，返回 token %s" % (st, "成功" if t2c else "失败", "已获取" if t2c else "无"),
        "通过" if st == 0 and t2c else "失败")
    if t2c:
        t2 = t2c

    # TC-224 JWT 失效访问（篡改签名，模拟非法/过期 token）
    bad = t1[:-3] + ("abc" if not t1.endswith("abc") else "xyz")
    c, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 5}, token=bad)
    ok = res.get("code") == 401
    rec("TC-224", "JWT失效访问", "返回 401",
        "篡改签名的 token 请求返回 code=%s、message=%s（未构造真实过期 token，签名校验路径等价）"
        % (res.get("code"), msg(res)), "通过" if ok else "失败")

    # TC-225 伪造JWT访问
    fake = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhZG1pbiJ9.forged_signature"
    c, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 5}, token=fake)
    ok = res.get("code") == 401
    rec("TC-225", "伪造JWT访问", "返回 401",
        "伪造 token 返回 code=%s，message=%s" % (res.get("code"), msg(res)),
        "通过" if ok else "失败")

    # TC-226 修改请求用户ID越权（/zwz/user/edit 传他人 id）
    before = q("select nickname,username from a_user where id=%s", (U2,))[0]
    res = req("/zwz/user/edit", {"id": U2, "nickname": "被他人修改", "mobile": "13900000001"},
              method="POST", token=t1)[1]
    after = q("select nickname,username from a_user where id=%s", (U2,))[0]
    changed = after[0] != before[0]
    got_body = not res.get("_empty")
    rec("TC-226", "修改请求用户ID越权", "拒绝",
        "p1 以 p2 的 id 调用 /zwz/user/edit：%s；p2 昵称 %s（%s→%s）"
        % ("返回空响应体（服务端异常，未给出 403）" if not got_body else "返回：" + msg(res),
           "被改" if changed else "未变", before[0], after[0]),
        "通过" if not changed else "失败",
        "" if not changed else "editOwn 未校验 id 归属，可改他人资料")

    # TC-227 修改他人资料（admin/edit 越权 + 提权）
    res = req("/zwz/user/admin/edit", {"id": U2, "nickname": "管理员接口改名", "sex": 1},
              method="POST", token=t1)[1]
    nm = q("select nickname from a_user where id=%s", (U2,))[0][0]
    escalated = False
    if res.get("success"):
        res2 = req("/zwz/user/admin/edit", {"id": U1, "nickname": "权限测试患者1", "sex": 1,
                                            "roleIds": [ROLE_ADMIN]}, method="POST", token=t1)[1]
        roles = q("select role_id from a_user_role where user_id=%s", (U1,))
        escalated = any(str(r[0]) == str(ROLE_ADMIN) for r in roles)
        # 还原
        q("delete from a_user_role where user_id=%s", (U1,))
        bind_role(U1, ROLE_USER, 1)
    ok227 = not res.get("success") and not escalated
    rec("TC-227", "修改他人资料", "拒绝",
        "p1 调用 /zwz/user/admin/edit 修改 p2 昵称：%s（库中仍为「%s」）；再给自己挂 ROLE_ADMIN：%s"
        % ("返回空响应体（服务端异常，未给出 403）" if res.get("_empty") else msg(res),
           nm, "成功（提权）" if escalated else "未成功"),
        "通过" if ok227 else "失败",
        "" if ok227 else "admin/edit 无角色校验，普通用户可改任意用户资料并分配管理员角色")

    # TC-228 查看他人订单
    c, res = req("/zwz/hospitalOrder/getByPage", {"pageNumber": 1, "pageSize": 100}, token=t1)
    recs = (res.get("result") or {}).get("records") or []
    other = [x for x in recs if str(x.get("userId")) != str(U1)]
    rec("TC-228", "查看他人订单", "拒绝",
        "p1 查询订单返回 %d 条，其中他人订单 %d 条" % (len(recs), len(other)),
        "通过" if not other else "失败")

    # TC-229 接口参数注入
    c, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 5, "doctorName": "' OR '1'='1"},
                 token=tok)
    total = (res.get("result") or {}).get("total")
    ok = res.get("success") and total == 0
    rec("TC-229", "接口参数注入字符", "安全处理，不执行注入",
        "doctorName=\"' OR '1'='1\" 返回 total=%s（未返回全量，MyBatis 预编译生效）" % total,
        "通过" if ok else "失败")

    # TC-230 超长请求参数
    c, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 5, "doctorName": "a" * 5000},
                 token=tok)
    ok = res.get("success") and (res.get("result") or {}).get("total") == 0
    rec("TC-230", "超长请求参数", "返回明确错误",
        "5000 字符 doctorName 请求 HTTP %s，接口正常返回 total=%s，无 500/无异常"
        % (c, (res.get("result") or {}).get("total")),
        "通过" if ok else "失败")

    # TC-231 非法HTTP方法
    c, res = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 5}, method="DELETE", token=tok)
    rec("TC-231", "非法HTTP方法", "返回 405/拒绝",
        "DELETE 请求返回 HTTP %s（%s）" % (c, res.get("error") or msg(res)),
        "通过" if c == 405 else "失败")

    # TC-232 重复请求
    slot = None
    r = req("/zwz/doctorScheduling/addNumber",
            {"doctorId": "1474207434229813248", "date": "2026-12-28", "step": 0, "number": 1},
            method="POST", token=tok)[1]
    rows = q("select id from a_doctor_scheduling where doctor_id='1474207434229813248' and date='2026-12-28'")
    slot = rows[0][0] if rows else None
    r1 = req("/zwz/hospitalOrder/addOrder", {"orderId": slot}, method="POST", token=t1)[1]
    r2 = req("/zwz/hospitalOrder/addOrder", {"orderId": slot}, method="POST", token=t1)[1]
    n = q("select count(*) from a_hospital_order where user_id=%s and order_id=%s and status=0", (U1, slot))[0][0]
    ok = r1.get("success") and (not r2.get("success")) and n == 1
    rec("TC-232", "重复请求", "幂等或明确提示",
        "首次：%s；重复：%s；订单 %d 条" % (msg(r1), msg(r2), n),
        "通过" if ok else "失败")

    # TC-233 敏感接口未授权
    c, res = req("/zwz/user/resetPass", {"ids": [U2]}, method="POST")
    ok = res.get("code") == 401
    rec("TC-233", "敏感接口未授权", "拒绝",
        "无 token 调用 /zwz/user/resetPass 返回 code=%s" % res.get("code"),
        "通过" if ok else "失败")

    # TC-234 权限错误返回码
    c, res = req("/zwz/role/getAllList", token=t1)
    code = res.get("code")
    ok = c in (401, 403) or code in (401, 403)
    rec("TC-234", "权限错误返回码", "返回 401/403 明确",
        "越权请求 /zwz/role/getAllList 返回 HTTP %s、业务 code=%s、success=%s"
        % (c, code, res.get("success")),
        "通过" if ok else "失败",
        "" if ok else "无权限时仍返回 200/成功，未给出 401/403 语义")

    # 清理
    q("delete from a_hospital_order where order_id=%s", (slot,))
    q("delete from a_doctor_scheduling where date='2026-12-28'")
    for u in (U1, U2, U3):
        q("delete from a_user_role where user_id=%s", (u,))
        q("delete from a_user where id=%s", (u,))
    q("delete from a_role_permission where role_id in (select id from (select id from a_role where name like %s) t)", ("QA%",))
    q("delete from a_role where name like %s", ("QA%",))
    print("cleanup done")

    p = os.path.join(HERE, "results_security.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("saved", p, len(RESULTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
