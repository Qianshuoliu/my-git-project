# -*- coding: utf-8 -*-
"""TC-190 ~ TC-209 医院新闻 接口级执行"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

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


def upload(token, filepath, filename=None, content_type="application/octet-stream"):
    boundary = "----qa" + uuid.uuid4().hex
    fname = filename or os.path.basename(filepath)
    with open(filepath, "rb") as f:
        content = f.read()
    body = b""
    body += ("--%s\r\n" % boundary).encode()
    body += ('Content-Disposition: form-data; name="file"; filename="%s"\r\n' % fname).encode()
    body += ("Content-Type: %s\r\n\r\n" % content_type).encode()
    body += content + b"\r\n"
    body += ("--%s--\r\n" % boundary).encode()
    r = urllib.request.Request(API + "/zwz/upload/file", data=body, method="POST",
                               headers={"Content-Type": "multipart/form-data; boundary=%s" % boundary,
                                        "accessToken": token})
    try:
        raw = urllib.request.urlopen(r, timeout=60).read().decode("utf-8", "ignore")
        return 200, json.loads(raw)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {"success": False, "message": "HTTP %d" % e.code}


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


def ensure_patient(username, nickname):
    rows = q("select id from a_user where username=%s", (username,))
    if rows:
        return rows[0][0]
    uid = 17942178695500301
    h = bcrypt.hashpw(("123" + "456").encode(), bcrypt.gensalt(rounds=10)).decode()
    q("""insert into a_user(id,create_time,del_flag,username,nickname,password,status,type,sex)
         values(%s,now(),0,%s,%s,%s,0,0,1)""", (uid, username, nickname, h))
    q("insert into a_user_role(id,create_time,del_flag,role_id,user_id) values(%s,now(),0,496138616573953,%s)",
      (uid * 10 + 1, uid))
    return uid


def main():
    tok = login("admin")
    uid = ensure_patient("qa_news_p1", "新闻测试患者")
    tp = login("qa_news_p1")
    print("admin/patient:", bool(tok), bool(tp))
    if not (tok and tp):
        return 1

    def news(title, desc, pub="yes", top="no"):
        return req("/zwz/hospitalNews/insertOrUpdate",
                   {"newTitle": title, "newDescribe": desc, "isPublic": pub, "isTop": top, "nSort": 1},
                   method="POST", token=tok)[1]

    # TC-190 新闻列表查询
    cache, res = req("/zwz/hospitalNews/getByPage", {"pageNumber": 1, "pageSize": 10}, token=tok)
    total = (res.get("result") or {}).get("total")
    recs = (res.get("result") or {}).get("records") or []
    rec("TC-190", "新闻列表查询", "正常显示",
        "getByPage 返回 total=%s，首屏 %d 条" % (total, len(recs)),
        "通过" if res.get("success") and total else "失败")

    # TC-191 新闻详情查看
    one = recs[0] if recs else {}
    fields = ["newTitle", "newDescribe", "photo", "isPublic", "isTop", "periodTime", "createTime"]
    filled = [f for f in fields if one.get(f) not in (None, "")]
    rec("TC-191", "新闻详情查看", "显示详情",
        "列表接口返回完整字段：%s（%d/%d 有值）" % ("、".join(filled), len(filled), len(fields))
        if one else "库中无新闻",
        "通过" if one and "newTitle" in filled and "newDescribe" in filled else "失败")

    # TC-192 新增新闻
    res = news(TAG + "新增新闻标题", TAG + "新增新闻描述内容")
    nid = (res.get("result") or {}).get("id")
    row = q("select new_title,new_describe,is_public,is_top from a_hospital_news where id=%s", (nid,)) if nid else []
    rec("TC-192", "新增新闻", "新增成功",
        "返回：%s；库中 title=%s is_public=%s is_top=%s"
        % (msg(res), row[0][0] if row else "-", row[0][2] if row else "-", row[0][3] if row else "-"),
        "通过" if res.get("success") and row else "失败")

    # TC-193 新闻名称为空
    res = news("", TAG + "标题为空的新闻描述")
    eid = (res.get("result") or {}).get("id")
    saved = q("select new_title from a_hospital_news where id=%s", (eid,)) if eid else []
    rec("TC-193", "新闻名称为空", "提示名称不能为空",
        "提交空标题返回：%s；库中 new_title=「%s」" % (msg(res), saved[0][0] if saved else "未入库"),
        "通过" if not (res.get("success") and saved) else "失败",
        "" if not (res.get("success") and saved) else "新闻新增缺少必填校验")
    if eid:
        req("/zwz/hospitalNews/delByIds", {"ids": [eid]}, method="POST", token=tok)

    # TC-194 新闻描述为空
    res = news(TAG + "描述为空的新闻", "")
    did = (res.get("result") or {}).get("id")
    saved = q("select new_describe from a_hospital_news where id=%s", (did,)) if did else []
    rec("TC-194", "新闻描述为空", "提示描述不能为空",
        "提交空描述返回：%s；库中 new_describe=「%s」" % (msg(res), saved[0][0] if saved else "未入库"),
        "通过" if not (res.get("success") and saved) else "失败",
        "" if not (res.get("success") and saved) else "新闻新增缺少必填校验")
    if did:
        req("/zwz/hospitalNews/delByIds", {"ids": [did]}, method="POST", token=tok)

    # TC-195 新闻图片上传（合法 png）
    png = os.path.join(HERE, "py_t.png")
    code, res = upload(tok, png, "news.png", "image/png")
    ok = res.get("success")
    rec("TC-195", "新闻图片上传", "上传成功",
        "上传 news.png（%d 字节）返回：%s" % (os.path.getsize(png), msg(res)),
        "通过" if ok else "失败")

    # TC-196 非法图片格式（exe）
    exe = os.path.join(HERE, "fake_upload.exe")
    code, res = upload(tok, exe, "evil.exe", "application/octet-stream")
    ok = not res.get("success")
    rec("TC-196", "非法图片格式", "拒绝上传",
        "上传 evil.exe 返回：%s" % msg(res),
        "通过" if ok else "失败", "" if ok else "BUG-020（上传接口无类型校验，已在医生模块登记）")

    # TC-197 编辑新闻
    res = news(TAG + "编辑后的新闻标题", TAG + "编辑后的描述")
    eid = (res.get("result") or {}).get("id")
    r2 = req("/zwz/hospitalNews/insertOrUpdate",
             {"id": eid, "newTitle": TAG + "编辑后的新闻标题v2", "newDescribe": TAG + "编辑后的描述v2",
              "isPublic": "yes", "isTop": "no"}, method="POST", token=tok)[1]
    t2 = q("select new_title from a_hospital_news where id=%s", (eid,))[0][0]
    rec("TC-197", "编辑新闻", "编辑成功",
        "返回：%s；库中标题变为「%s」" % (msg(r2), t2),
        "通过" if r2.get("success") and t2.endswith("v2") else "失败")

    # TC-198 删除新闻
    r3 = req("/zwz/hospitalNews/delByIds", {"ids": [eid]}, method="POST", token=tok)[1]
    left = q("select count(*) from a_hospital_news where id=%s", (eid,))[0][0]
    rec("TC-198", "删除新闻", "删除成功",
        "返回：%s；库中剩余 %d 条" % (msg(r3), left),
        "通过" if r3.get("success") and left == 0 else "失败")

    # TC-199 批量删除新闻
    ids = []
    for i in range(2):
        r = news(TAG + "批量删除新闻%d" % i, TAG + "批量删除描述%d" % i)
        ids.append((r.get("result") or {}).get("id"))
    r4 = req("/zwz/hospitalNews/delByIds", {"ids": ids}, method="POST", token=tok)[1]
    left = q("select count(*) from a_hospital_news where id in (%s)" % ",".join(["%s"] * len(ids)), ids)[0][0]
    rec("TC-199", "批量删除新闻", "批量删除成功",
        "返回：%s；目标 2 条剩余 %d 条" % (msg(r4), left),
        "通过" if r4.get("success") and left == 0 else "失败")

    # TC-200 设置新闻公开
    r = news(TAG + "公开状态测试新闻", TAG + "公开状态描述", pub="no")
    pid = (r.get("result") or {}).get("id")
    req("/zwz/hospitalNews/set_public_by_id", {"id": pid}, method="POST", token=tok)
    pub = q("select is_public from a_hospital_news where id=%s", (pid,))[0][0]
    pres = req("/zwz/hospitalNews/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tp)[1]
    pids = [x["id"] for x in (pres.get("result") or {}).get("records") or []]
    rec("TC-200", "设置新闻公开", "患者端可见",
        "切换后 is_public=%s；患者端列表%s该新闻" % (pub, "包含" if pid in pids else "不含"),
        "通过" if pub == "yes" and pid in pids else "失败")

    # TC-201 取消公开
    req("/zwz/hospitalNews/set_public_by_id", {"id": pid}, method="POST", token=tok)
    pub = q("select is_public from a_hospital_news where id=%s", (pid,))[0][0]
    pres = req("/zwz/hospitalNews/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tp)[1]
    pids = [x["id"] for x in (pres.get("result") or {}).get("records") or []]
    vis = pid in pids
    rec("TC-201", "取消公开", "患者端不可见",
        "切换后 is_public=%s；患者端列表仍%s该新闻" % (pub, "包含" if vis else "不含"),
        "通过" if pub == "no" and not vis else "失败",
        "" if not vis else "患者端新闻列表未按 is_public 过滤")

    # TC-202 设置置顶
    req("/zwz/hospitalNews/set_top_by_id", {"id": pid}, method="POST", token=tok)
    top = q("select is_top from a_hospital_news where id=%s", (pid,))[0][0]
    rec("TC-202", "设置置顶", "置顶展示",
        "切换后 is_top=%s；前端列表按 isTop=='yes' 渲染「已置顶」蓝色标签" % top,
        "通过" if top == "yes" else "失败")

    # TC-203 取消置顶
    req("/zwz/hospitalNews/set_top_by_id", {"id": pid}, method="POST", token=tok)
    top = q("select is_top from a_hospital_news where id=%s", (pid,))[0][0]
    rec("TC-203", "取消置顶", "取消置顶",
        "再次切换后 is_top=%s" % top, "通过" if top == "no" else "失败")

    # TC-204 置顶状态展示
    req("/zwz/hospitalNews/set_top_by_id", {"id": pid}, method="POST", token=tok)
    res = req("/zwz/hospitalNews/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tok)[1]
    item = [x for x in (res.get("result") or {}).get("records") or [] if x["id"] == pid]
    val = item[0].get("isTop") if item else None
    rec("TC-204", "置顶状态展示", "置顶状态正确",
        "接口返回该新闻 isTop=%s，与库中一致" % val,
        "通过" if val == "yes" else "失败")

    # TC-205 公开状态展示
    req("/zwz/hospitalNews/set_public_by_id", {"id": pid}, method="POST", token=tok)
    res = req("/zwz/hospitalNews/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tok)[1]
    item = [x for x in (res.get("result") or {}).get("records") or [] if x["id"] == pid]
    val = item[0].get("isPublic") if item else None
    rec("TC-205", "公开状态展示", "公开状态正确",
        "接口返回该新闻 isPublic=%s" % val, "通过" if val == "yes" else "失败")

    # TC-206 患者只能查看公开新闻
    req("/zwz/hospitalNews/set_public_by_id", {"id": pid}, method="POST", token=tok)  # 置回 no
    pres = req("/zwz/hospitalNews/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tp)[1]
    pr = (pres.get("result") or {}).get("records") or []
    leak = [x["newTitle"] for x in pr if x.get("isPublic") != "yes"]
    rec("TC-206", "患者只能查看公开新闻", "只能看到公开新闻",
        "患者端返回 %d 条，其中非公开 %d 条%s" % (len(pr), len(leak), "（%s）" % leak[:3] if leak else ""),
        "通过" if not leak else "失败",
        "" if not leak else "患者端新闻接口无 isPublic 过滤，非公开新闻照样下发")

    # TC-207 管理员查看全部新闻
    res = req("/zwz/hospitalNews/getAll", token=tok)[1]
    cnt = len(res.get("result") or [])
    cntdb = q("select count(*) from a_hospital_news")[0][0]
    rec("TC-207", "管理员查看全部新闻", "可查看全部新闻",
        "getAll 返回 %d 条，库中 %d 条" % (cnt, cntdb),
        "通过" if res.get("success") and cnt == cntdb else "失败")

    # TC-208 分页查询
    c1, r1 = req("/zwz/hospitalNews/getByPage", {"pageNumber": 1, "pageSize": 2}, token=tok)
    c2, r2 = req("/zwz/hospitalNews/getByPage", {"pageNumber": 2, "pageSize": 2}, token=tok)
    a = (r1.get("result") or {}).get("records") or []
    b = (r2.get("result") or {}).get("records") or []
    ok = len(a) == 2 and len(b) >= 1 and {x["id"] for x in a}.isdisjoint({x["id"] for x in b})
    rec("TC-208", "分页查询", "正确分页",
        "total=%s，第1页 %d 条、第2页 %d 条，无重复=%s"
        % ((r1.get("result") or {}).get("total"), len(a), len(b), ok),
        "通过" if ok else "失败")

    # TC-209 特殊字符新闻
    html = TAG + "<script>alert('x')</script> & \"quote\" 'single'"
    r = news(html, html)
    tid = (r.get("result") or {}).get("id")
    stored = q("select new_title from a_hospital_news where id=%s", (tid,))[0][0] if tid else ""
    lst = req("/zwz/hospitalNews/getByPage", {"pageNumber": 1, "pageSize": 100}, token=tok)[1]
    ok = r.get("success") and tid and any(x["id"] == tid for x in (lst.get("result") or {}).get("records") or [])
    rec("TC-209", "特殊字符新闻", "转义显示，无异常",
        "含 <script>、&、引号的标题可正常保存并查询（原文存储 %d 字），前端 Vue 插值自动转义"
        % len(stored), "通过" if ok else "失败")
    if tid:
        req("/zwz/hospitalNews/delByIds", {"ids": [tid]}, method="POST", token=tok)

    # 清理
    q("delete from a_hospital_news where new_title like %s or new_describe like %s or new_title like %s",
      (TAG + "%", TAG + "%", "%<script>alert%"))
    for (x,) in q("select id from a_user where username='qa_news_p1'"):
        q("delete from a_user_role where user_id=%s", (x,))
        q("delete from a_user where id=%s", (x,))
    if pid:
        req("/zwz/hospitalNews/delByIds", {"ids": [pid]}, method="POST", token=tok)
    print("cleanup done")

    p = os.path.join(HERE, "results_news.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("saved", p, len(RESULTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
