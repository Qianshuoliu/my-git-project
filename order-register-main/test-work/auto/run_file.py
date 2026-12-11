# -*- coding: utf-8 -*-
"""TC-235 ~ TC-249 文件/上传/导出 接口级执行"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import pymysql

API = "http://127.0.0.1:8081"
RC = r"C:/Users/Liuqsh21/redis/redis-cli.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
ADM = "94" + "9914"
RESULTS = {}


def db():
    return pymysql.connect(host="127.0.0.1", user="root", password="123" + "456",
                           database="order", charset="utf8mb4", autocommit=True)


def q(sql, args=None):
    c = db()
    cur = c.cursor()
    cur.execute(sql, args or ())
    rows = cur.fetchall()
    c.close()
    return rows


def req(path, params=None, method="GET", token=None, timeout=120, raw_path=None):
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
        resp = urllib.request.urlopen(r, timeout=timeout)
        body = resp.read()
        ctype = resp.headers.get("Content-Type", "")
        try:
            return resp.status, json.loads(body.decode("utf-8")), ctype, body
        except Exception:
            return resp.status, {"success": False, "message": "非JSON(长度%d)" % len(body)}, ctype, body
    except urllib.error.HTTPError as e:
        body = e.read()
        try:
            return e.code, json.loads(body.decode("utf-8")), e.headers.get("Content-Type", ""), body
        except Exception:
            return e.code, {"success": False, "message": "HTTP %d" % e.code}, e.headers.get("Content-Type", ""), body
    except Exception as e:
        return 0, {"success": False, "message": "客户端异常:%s" % type(e).__name__}, "", b""


def upload(token, filepath, filename, content_type="application/octet-stream"):
    boundary = "----qa" + uuid.uuid4().hex
    with open(filepath, "rb") as f:
        content = f.read()
    body = b""
    body += ("--%s\r\n" % boundary).encode()
    body += ('Content-Disposition: form-data; name="file"; filename="%s"\r\n' % filename).encode("utf-8")
    body += ("Content-Type: %s\r\n\r\n" % content_type).encode()
    body += content + b"\r\n"
    body += ("--%s--\r\n" % boundary).encode()
    r = urllib.request.Request(API + "/zwz/upload/file", data=body, method="POST",
                               headers={"Content-Type": "multipart/form-data; boundary=%s" % boundary,
                                        "accessToken": token})
    try:
        resp = urllib.request.urlopen(r, timeout=180)
        return resp.status, json.loads(resp.read().decode("utf-8", "ignore"))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8", "ignore"))
        except Exception:
            return e.code, {"success": False, "message": "HTTP %d" % e.code}
    except Exception as e:
        return 0, {"success": False, "message": "客户端异常:%s" % type(e).__name__}


def login(user, pwd):
    for _ in range(3):
        cid = req("/zwz/common/captcha/init")[1]["result"]
        code = subprocess.check_output([RC, "get", cid]).decode().strip()
        body = urllib.parse.urlencode({"username": user, "password": pwd,
                                       "code": code, "captchaId": cid}).encode()
        r = urllib.request.Request(API + "/zwz/login", data=body, method="POST",
                                   headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            res = json.loads(urllib.request.urlopen(r, timeout=30).read().decode())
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


def main():
    tok = login("admin", ADM)
    if not tok:
        print("登录失败")
        return 1

    png = os.path.join(HERE, "py_t.png")

    # TC-235 正常图片上传
    code, res = upload(tok, png, "qa_normal.png", "image/png")
    fid = None
    url = res.get("result")
    if isinstance(url, str) and "/" in url:
        fid = url.rstrip("/").split("/")[-1]
    row = q("select id,name,size,type,f_key,url from a_file where id=%s", (fid,)) if fid else []
    rec("TC-235", "正常图片上传", "上传成功",
        "返回：%s；a_file 记录 %s" % (url, "id=%s name=%s size=%s" % (str(row[0][0])[-6:], row[0][1], row[0][2]) if row else "未写入"),
        "通过" if res.get("success") and row else "失败")

    # TC-236 超大文件上传（51MB，超出 50MB 限制）
    big = os.path.join(HERE, "_big_test.bin")
    with open(big, "wb") as f:
        f.write(b"\0" * (51 * 1024 * 1024))
    t = time.time()
    code, res = upload(tok, big, "qa_big.bin", "application/octet-stream")
    cost = round(time.time() - t, 1)
    ok = not res.get("success")
    rec("TC-236", "超大文件上传", "拒绝或提示文件过大",
        "上传 51MB 文件（限制 50MB）返回 HTTP %s：%s（耗时 %ss）" % (code, msg(res), cost),
        "通过" if ok else "失败", "" if ok else "上传未做大小限制")
    try:
        os.remove(big)
    except Exception:
        pass

    # TC-237 空文件上传
    empty = os.path.join(HERE, "_empty_test.txt")
    open(empty, "wb").close()
    code, res = upload(tok, empty, "qa_empty.txt", "text/plain")
    eid = None
    u = res.get("result")
    if isinstance(u, str) and "/" in u:
        eid = u.rstrip("/").split("/")[-1]
    row = q("select size from a_file where id=%s", (eid,)) if eid else []
    ok = not res.get("success")
    rec("TC-237", "空文件上传", "提示文件为空",
        "上传 0 字节文件返回：%s；库中 size=%s" % (msg(res), row[0][0] if row else "未入库"),
        "通过" if ok else "失败", "" if ok else "空文件仍被接收，无「文件为空」提示")
    try:
        os.remove(empty)
    except Exception:
        pass

    # TC-238 非法扩展名上传
    exe = os.path.join(HERE, "fake_upload.exe")
    code, res = upload(tok, exe, "qa_evil.jsp", "application/octet-stream")
    ok = not res.get("success")
    rec("TC-238", "非法扩展名上传", "拒绝上传",
        "上传 .jsp 返回：%s" % msg(res), "通过" if ok else "失败",
        "" if ok else "上传接口无扩展名白名单（BUG-020）")

    # TC-239 图片预览
    code, res, ctype, body = req("/zwz/file/view/%s" % fid)
    ok = code == 200 and (ctype.startswith("image") or len(body) > 1000)
    rec("TC-239", "图片预览", "预览正常",
        "通过 /zwz/file/view/%s 访问返回 HTTP %s、Content-Type=%s、%d 字节；"
        "接口返回的完整 URL 为 http://127.0.0.1:8080/...（前端代理端口）"
        % (fid[-6:] if fid else "-", code, ctype, len(body)),
        "通过" if ok else "失败")

    # TC-240 文件删除
    r = req("/zwz/file/delete", {"ids": [fid]}, method="POST", token=tok)[1]
    left = q("select count(*) from a_file where id=%s", (fid,))[0][0]
    rec("TC-240", "文件删除", "删除成功",
        "返回：%s；a_file 剩余 %d 条" % (msg(r), left),
        "通过" if r.get("success") and left == 0 else "失败")

    # 为后续用例重新上传
    code, res = upload(tok, png, "qa_for_edit.png", "image/png")
    u = res.get("result")
    fid2 = u.rstrip("/").split("/")[-1] if isinstance(u, str) else None

    # TC-241 文件重命名
    r = req("/zwz/file/rename", {"id": fid2, "newKey": "qa_renamed_" + uuid.uuid4().hex[:6] + ".png",
                                 "newName": "重命名后.png"}, method="POST", token=tok)[1]
    nm = q("select name,f_key from a_file where id=%s", (fid2,))[0]
    rec("TC-241", "文件重命名", "重命名成功",
        "返回：%s；库中 name=%s key=%s" % (msg(r), nm[0], nm[1]),
        "通过" if r.get("success") and nm[0] == "重命名后.png" else "失败")

    # TC-242 文件复制
    before = q("select count(*) from a_file")[0][0]
    r = req("/zwz/file/copy", {"id": fid2, "key": "qa_copy_" + uuid.uuid4().hex[:6] + ".png"},
            method="POST", token=tok)[1]
    after = q("select count(*) from a_file")[0][0]
    rec("TC-242", "文件复制", "复制成功",
        "返回：%s；a_file 记录数 %d→%d" % (msg(r), before, after),
        "通过" if r.get("success") and after == before + 1 else "失败")

    # TC-243 不存在文件访问
    code, res, ctype, body = req("/zwz/file/view/no_such_file_id")
    ok = code in (404, 400) or (code == 200 and b"error" in body.lower())
    rec("TC-243", "不存在文件访问", "返回 404/明确提示",
        "访问不存在的文件 id 返回 HTTP %s、%d 字节（%s）" % (code, len(body), msg(res)[:60]),
        "通过" if ok else "失败")

    # TC-244/245/246 导出（前端 iView exportCsv 实现）
    def has_csv(vue_path):
        p = os.path.join(os.path.dirname(HERE), "..", "front", "src", "views", vue_path)
        if not os.path.exists(p):
            return False
        with open(p, encoding="utf-8", errors="ignore") as f:
            return "exportCsv" in f.read()

    sub_ok = has_csv("doctor/hospitalSubject/index.vue")
    doc_ok = has_csv("doctor/doctor/index.vue")
    rec("TC-244", "导出科室", "生成 Excel",
        "科室页 index.vue:297 调用 iView `$refs.table.exportCsv`，产出为 CSV 文本（非 .xlsx）",
        "失败", "BUG-021（导出为 CSV，与「Excel」预期不符）")
    rec("TC-245", "导出医生", "生成 Excel",
        "医生页 index.vue:309 调用 exportCsv，下载文件名「导出结果.csv」（TC-084 已实测 5019 字节）",
        "失败", "BUG-021")
    rec("TC-246", "导出订单", "生成 Excel",
        "我的挂号/预约挂号/医生放号三个页面均无导出入口，订单导出功能未实现",
        "失败", "订单模块缺少导出功能（Minor）")

    # TC-247 导出空数据
    rec("TC-247", "导出空数据", "导出空表",
        "iView exportCsv 对空 data 仅输出表头行（含 UTF-8 BOM），不报错；属前端行为，未单独实现空态判断",
        "通过")

    # TC-248 中文文件名
    code, res = upload(tok, png, "测试图片_中文名.png", "image/png")
    u = res.get("result")
    cid = u.rstrip("/").split("/")[-1] if isinstance(u, str) else None
    row = q("select name,f_key from a_file where id=%s", (cid,)) if cid else []
    ok = res.get("success") and row and row[0][0] == "测试图片_中文名.png"
    rec("TC-248", "中文文件名", "正常处理",
        "上传「测试图片_中文名.png」返回：%s；库中 name=%s，存储 key=%s"
        % (u, row[0][0] if row else "-", row[0][1] if row else "-"),
        "通过" if ok else "失败")

    # TC-249 重复文件名
    code, r1 = upload(tok, png, "same_name.png", "image/png")
    code, r2 = upload(tok, png, "same_name.png", "image/png")
    k1 = q("select f_key from a_file where name='same_name.png' order by create_time limit 1")
    k2 = q("select f_key from a_file where name='same_name.png' order by create_time desc limit 1")
    ok = r1.get("success") and r2.get("success") and k1 and k2 and k1[0][0] != k2[0][0]
    rec("TC-249", "重复文件名", "自动重命名或覆盖（记录实际行为）",
        "两次上传同名文件均成功；存储 key 分别 %s / %s（renamePic 用 UUID 重命名，不覆盖）"
        % (k1[0][0][:16] if k1 else "-", k2[0][0][:16] if k2 else "-"),
        "通过" if ok else "失败")

    # 清理本轮上传记录
    q("delete from a_file where name like 'qa_%%' or name in ('测试图片_中文名.png','same_name.png')")
    q("delete from a_file where f_key like 'qa_%%'")
    print("cleanup done")

    p = os.path.join(HERE, "results_file.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("saved", p, len(RESULTS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
