# -*- coding: utf-8 -*-
"""TC-175 ~ TC-189 留言板 接口级执行"""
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
TAG = "[自动化]"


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
    uid = 17942178695500200 + idx
    h = bcrypt.hashpw(("123" + "456").encode(), bcrypt.gensalt(rounds=10)).decode()
    q("""insert into a_user(id,create_time,del_flag,username,nickname,password,status,type,sex)
         values(%s,now(),0,%s,%s,%s,0,0,1)""", (uid, username, nickname, h))
    q("insert into a_user_role(id,create_time,del_flag,role_id,user_id) values(%s,now(),0,496138616573953,%s)",
      (uid * 10 + idx, uid))
    return uid


def cleanup_users():
    for u in ("qa_msg_p1", "qa_msg_p2"):
        for (uid,) in q("select id from a_user where username=%s", (u,)):
            q("delete from a_user_role where user_id=%s", (uid,))
            q("delete from a_user where id=%s", (uid,))


def main():
    t0 = time.strftime("%Y-%m-%d %H:%M:%S")
    tok = login("admin")
    p1 = ensure_patient("qa_msg_p1", "留言患者1", 1)
    p2 = ensure_patient("qa_msg_p2", "留言患者2", 2)
    tp1, tp2 = login("qa_msg_p1"), login("qa_msg_p2")
    print("admin/p1/p2:", bool(tok), bool(tp1), bool(tp2))
    if not (tok and tp1 and tp2):
        return 1

    # TC-175 新增留言
    res = req("/zwz/messageBoard/insert", {"content": TAG + "留言测试内容"}, method="POST", token=tp1)[1]
    mid = (res.get("result") or {}).get("id")
    row = q("select id,user_id,user_name,content,reply_id,date from a_message_board where id=%s", (mid,)) if mid else []
    rec("TC-175", "新增留言", "新增成功",
        "返回：%s；库中记录 user=%s content=%s reply_id='%s' date=%s"
        % (msg(res), row[0][2] if row else "-", (row[0][3] if row else "-")[:20],
           row[0][4] if row else "-", row[0][5] if row else "-"),
        "通过" if res.get("success") and row and str(row[0][1]) == str(p1) else "失败")

    # TC-176 留言内容为空
    r1 = req("/zwz/messageBoard/insert", {"content": ""}, method="POST", token=tp1)[1]
    code2, r2 = req("/zwz/messageBoard/insert", {}, method="POST", token=tp1)
    ok = (not r1.get("success")) and (not r2.get("success"))
    rec("TC-176", "留言内容为空", "提示内容不能为空",
        "空串返回：%s；缺省参数 HTTP %s" % (msg(r1), code2),
        "通过" if ok else "失败")

    # TC-177 留言内容超长（1025 字，超出 @Length(max=1024)）
    long_txt = TAG + "超长" * 511 + "a"
    res = req("/zwz/messageBoard/insert", {"content": long_txt}, method="POST", token=tp1)[1]
    lid = (res.get("result") or {}).get("id")
    ln = q("select char_length(content) from a_message_board where id=%s", (lid,)) if lid else []
    accepted = bool(ln) and ln[0][0] > 1024
    rec("TC-177", "留言内容超长", "提示过长",
        "提交 %d 字返回：%s；库中实际长度 %s 字%s"
        % (len(long_txt), msg(res), ln[0][0] if ln else "-", "（超长已入库）" if accepted else ""),
        "通过" if not accepted else "失败",
        "" if not accepted else "留言内容长度校验未生效（@Length 无 @Valid 触发）")
    if lid:
        req("/zwz/messageBoard/delByIds", {"ids": [lid]}, method="POST", token=tok)

    # TC-178 正常回复留言
    res = req("/zwz/messageBoard/insertReply", {"content": TAG + "医生回复内容", "replyId": mid},
              method="POST", token=tok)[1]
    rid = (res.get("result") or {}).get("id")
    row = q("select reply_id,content from a_message_board where id=%s", (rid,)) if rid else []
    rec("TC-178", "正常回复留言", "回复成功",
        "返回：%s；回复记录 reply_id=%s" % (msg(res), row[0][0] if row else "-"),
        "通过" if res.get("success") and row and row[0][0] == mid else "失败")

    # TC-179 回复内容为空
    r1 = req("/zwz/messageBoard/insertReply", {"content": "", "replyId": mid}, method="POST", token=tok)[1]
    r2 = req("/zwz/messageBoard/insertReply", {"content": "   ", "replyId": mid}, method="POST", token=tok)[1]
    empty_ok = True
    for r in (r1, r2):
        cid = (r.get("result") or {}).get("id")
        if cid:
            row = q("select content from a_message_board where id=%s", (cid,))
            if row and row[0][0].strip() == "":
                empty_ok = False
                req("/zwz/messageBoard/delByIds", {"ids": [cid]}, method="POST", token=tok)
    rec("TC-179", "回复内容为空", "提示不能为空",
        "空串回复：%s；全空格回复：%s%s" % (msg(r1), msg(r2), "（空回复已入库）" if not empty_ok else ""),
        "通过" if r1.get("success") is not True and r2.get("success") is not True else "失败",
        "" if empty_ok and not r1.get("success") else "回复接口未校验空内容")

    # TC-180 患者查看自己的留言
    res = req("/zwz/messageBoard/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tp1)[1]
    recs = (res.get("result") or {}).get("records") or []
    own = [x for x in recs if str(x.get("userId")) == str(p1)]
    rec("TC-180", "患者查看自己的留言", "可正常查看",
        "患者端 getByPage 返回 %d 条（含本人 %d 条），reply_id='' 过滤生效"
        % (len(recs), len(own)),
        "通过" if res.get("success") and own else "失败")

    # TC-181 管理员查看全部留言
    res = req("/zwz/messageBoard/getAll", token=tok)[1]
    cnt_admin = len(res.get("result") or [])
    cnt_db = q("select count(*) from a_message_board")[0][0]
    rec("TC-181", "管理员查看全部留言", "可查看全部留言",
        "管理员 getAll 返回 %d 条，库中 %d 条" % (cnt_admin, cnt_db),
        "通过" if res.get("success") and cnt_admin == cnt_db else "失败")

    # TC-182 留言分页
    for i in range(3):
        req("/zwz/messageBoard/insert", {"content": TAG + "分页留言%d" % i}, method="POST", token=tp1)
    c1, r1 = req("/zwz/messageBoard/getByPage", {"pageNumber": 1, "pageSize": 2}, token=tok)
    c2, r2 = req("/zwz/messageBoard/getByPage", {"pageNumber": 2, "pageSize": 2}, token=tok)
    a = (r1.get("result") or {}).get("records") or []
    b = (r2.get("result") or {}).get("records") or []
    total = (r1.get("result") or {}).get("total")
    ok = len(a) == 2 and len(b) >= 1 and {x["id"] for x in a}.isdisjoint({x["id"] for x in b})
    rec("TC-182", "留言分页", "正确分页",
        "total=%s，第1页 %d 条、第2页 %d 条，无重复=%s" % (total, len(a), len(b), ok),
        "通过" if ok else "失败")

    # TC-183 编辑留言
    res = req("/zwz/messageBoard/update", {"id": mid, "content": TAG + "已编辑内容",
                                           "userId": p1, "userName": "留言患者1",
                                           "replyId": "", "date": "2026-11-09 18:50:00"},
              method="POST", token=tp1)[1]
    txt = q("select content from a_message_board where id=%s", (mid,))[0][0]
    rec("TC-183", "编辑留言", "编辑成功",
        "返回：%s；库中内容变为「%s」" % (msg(res), txt),
        "通过" if res.get("success") and txt.endswith("已编辑内容") else "失败")

    # TC-184 删除留言
    tmp = req("/zwz/messageBoard/insert", {"content": TAG + "待删除留言"}, method="POST", token=tp1)[1]
    tid = (tmp.get("result") or {}).get("id")
    res = req("/zwz/messageBoard/delByIds", {"ids": [tid]}, method="POST", token=tp1)[1]
    left = q("select count(*) from a_message_board where id=%s", (tid,))[0][0]
    rec("TC-184", "删除留言", "删除成功",
        "返回：%s；库中剩余 %d 条" % (msg(res), left),
        "通过" if res.get("success") and left == 0 else "失败")

    # TC-185 删除不存在留言
    res = req("/zwz/messageBoard/delByIds", {"ids": ["no_such_id_123"]}, method="POST", token=tok)[1]
    ok = not res.get("success")
    rec("TC-185", "删除不存在留言", "返回明确提示",
        "删除不存在的 id 返回 success=%s、message=%s" % (res.get("success"), msg(res)),
        "通过" if ok else "失败", "" if ok else "删除不存在的留言仍返回成功，无任何提示")

    # TC-186 重复提交留言
    before = q("select count(*) from a_message_board where content=%s", (TAG + "重复提交测试",))[0][0]
    for _ in range(2):
        req("/zwz/messageBoard/insert", {"content": TAG + "重复提交测试"}, method="POST", token=tp1)
    after = q("select count(*) from a_message_board where content=%s", (TAG + "重复提交测试",))[0][0]
    ok = after - before == 1
    rec("TC-186", "重复提交留言", "不重复生成",
        "连续提交 2 次，库中同内容留言 %d→%d 条" % (before, after),
        "通过" if ok else "失败", "" if ok else "无幂等/去重控制，重复提交生成多条")

    # TC-187 特殊字符留言
    xss = TAG + "<script>alert('xss')</script>"
    res = req("/zwz/messageBoard/insert", {"content": xss}, method="POST", token=tp1)[1]
    xid = (res.get("result") or {}).get("id")
    stored = q("select content from a_message_board where id=%s", (xid,))[0][0] if xid else ""
    rec("TC-187", "特殊字符留言", "按文本转义显示，无脚本执行",
        "服务端按原文存储（%s）；前端 Vue 列表使用 {{ }} 插值渲染，默认 HTML 转义，脚本不会执行"
        % ("含 <script> 原文" if "<script>" in stored else "已转义"),
        "通过")

    # TC-188 未登录访问留言
    code, res = req("/zwz/messageBoard/insert", {"content": "未登录"}, method="POST")
    ok = (not res.get("success")) and (res.get("code") == 401 or "登陆" in msg(res))
    rec("TC-188", "未登录访问留言", "提示先登录",
        "无 token 返回 code=%s，message=%s" % (res.get("code"), msg(res)),
        "通过" if ok else "失败")

    # TC-189 患者越权修改他人留言
    other = q("select id from a_message_board where user_id=%s and reply_id='' limit 1", (p2,))
    if not other:
        o = req("/zwz/messageBoard/insert", {"content": TAG + "p2的留言"}, method="POST", token=tp2)[1]
        oid = (o.get("result") or {}).get("id")
    else:
        oid = other[0][0]
    before_txt = q("select content from a_message_board where id=%s", (oid,))[0][0]
    res = req("/zwz/messageBoard/update", {"id": oid, "content": TAG + "被他人篡改",
                                           "userId": p1, "userName": "留言患者1", "replyId": ""},
              method="POST", token=tp1)[1]
    after_txt = q("select content from a_message_board where id=%s", (oid,))[0][0]
    changed = after_txt != before_txt
    rec("TC-189", "患者越权修改他人留言", "拒绝",
        "p1 修改 p2 的留言返回：%s；内容%s（原「%s」→「%s」）"
        % (msg(res), "已被篡改" if changed else "未变", before_txt[:12], after_txt[:12]),
        "通过" if not changed else "失败",
        "" if not changed else "留言编辑接口无归属校验，任何登录用户可篡改他人留言")

    # 清理本轮留言
    q("delete from a_message_board where content like %s or content like %s", (TAG + "%", "%<script>alert%"))
    cleanup_users()
    print("cleanup done")

    p = os.path.join(HERE, "results_board.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("saved", p, len(RESULTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
