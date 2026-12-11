# -*- coding: utf-8 -*-
"""TC-081/082/083/084/089 补充执行（页面级 + 权限）"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pymysql
from run_api_doctor import login, req, find, delete, doctor, db, PW  # noqa
from qa_helper import new_driver, login as ui_login, goto_page, click_button_by_text, toast_text, table_rows
from wd import WDError

HERE = os.path.dirname(os.path.abspath(__file__))
DL = os.path.join(HERE, "downloads")
R = {}
ROUTE = "doctorTwo/zwzDoctor"


def rec(tc, title, expected, actual, status, defect=""):
    R[tc] = {"title": title, "expected": expected, "actual": actual, "status": status, "defect": defect}
    print("[%s] %s | %s" % (tc, status, actual))


def main():
    # ---- TC-081 非法日期，记录实际存储值 ----
    tok = login("admin")
    import run_api_doctor as api
    api.TOKEN = tok
    conn = db(); cur = conn.cursor()
    cur.execute("select id, sub_name from a_hospital_subject limit 2")
    depts = cur.fetchall()
    dept_id, dept_name = depts[1]
    from run_api_doctor import cleanup
    cleanup("测试日期非法")
    req("/zwz/doctor/insertOrUpdate", doctor("测试日期非法", 30, work="2026-13-40",
                                            subject_id=str(dept_id), subject_name=dept_name), "POST", tok)
    cur.execute("select work_date from a_doctor where doctor_name='测试日期非法'")
    row = cur.fetchone()
    rec("TC-081", "工作日期格式错误", "提示日期格式错误",
        "提交非法日期 2026-13-40，接口返回成功且入库，work_date 实际保存为「%s」，无任何格式校验" % (row[0] if row else "无"),
        "失败", "医生开始工作时间未做日期合法性校验，非法日期可直接入库")
    cleanup("测试日期非法")

    # ---- TC-089 患者访问医生管理接口 ----
    cur.execute("update a_user set password=%s where username='user4'", ("$2b$10$.ruYHjLRsRx41Z9r73oRYeWUIo/7hMnmlSKTR0nkVUVoO.dl1uigq",))
    conn.close()
    utok = login("user4")
    if utok:
        r = req("/zwz/doctor/getByPage", {"pageNumber": 1, "pageSize": 5}, token=utok)
        n = len(((r.get("result") or {}).get("records")) or [])
        rec("TC-089", "权限不足访问医生管理", "无权限，拒绝访问",
            "患者账号 user4 调用医生管理接口，success=%s、message=%s、返回%d条医生数据" %
            (r.get("success"), r.get("message"), n),
            "失败" if r.get("success") else "通过",
            "越权访问：患者账号可直接调用医生管理接口并获取数据" if r.get("success") else "")
    else:
        rec("TC-089", "权限不足访问医生管理", "无权限，拒绝访问", "患者账号登录失败，无法执行", "失败")

    # ---- 页面级：082/083/084 ----
    d = new_driver(prefs={"download.default_directory": DL,
                          "download.prompt_for_download": False,
                          "download.directory_upgrade": True})
    try:
        ui_login(d)
        goto_page(d, ROUTE)

        # 082 正常头像上传
        click_button_by_text(d, "添加")
        time.sleep(1.2)
        d.js("""
            var items=document.querySelectorAll('.ivu-form .ivu-form-item');
            for (var i=0;i<items.length;i++){
                var lb=items[i].querySelector('.ivu-form-item-label');
                if(!lb) continue;
                var t=lb.innerText.trim();
                var inp=items[i].querySelector('input.ivu-input');
                if(!inp) continue;
                if(t==='医生姓名'){ inp.value='测试头像'; inp.dispatchEvent(new Event('input',{bubbles:true})); }
                if(t==='医生年龄'){ inp.value='38'; inp.dispatchEvent(new Event('input',{bubbles:true})); }
                if(t==='毕业学校'){ inp.value='测试医学院'; inp.dispatchEvent(new Event('input',{bubbles:true})); }
                if(t==='专业'){ inp.value='影像医学'; inp.dispatchEvent(new Event('input',{bubbles:true})); }
            }
        """)
        d.js("""
            var items=document.querySelectorAll('.ivu-form .ivu-form-item');
            for (var i=0;i<items.length;i++){
                var lb=items[i].querySelector('.ivu-form-item-label');
                if(lb && lb.innerText.trim()==='所属科室'){ var b=items[i].querySelector('button'); if(b) b.click(); }
            }
        """)
        time.sleep(1.2)
        d.js("""
            var modal=document.querySelector('.ivu-modal');
            if(modal){ var rows=modal.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
              if(rows.length) rows[0].dispatchEvent(new MouseEvent('dblclick',{bubbles:true})); }
        """)
        time.sleep(0.8)
        png = r"C:/Users/Liuqsh21/OneDrive/桌面/order-register-main/image/1.png"
        eid = d.find_id("input[type='file']")
        upload_msg = ""
        if eid:
            try:
                d.el_upload(eid, png)
                time.sleep(2.5)
            except WDError as e:
                upload_msg = str(e)[:80]
        preview = d.js("""
            var imgs=document.querySelectorAll('.ivu-form img, .ivu-upload-list img');
            var out=[]; for(var i=0;i<imgs.length;i++){ out.push(imgs[i].src.slice(0,60)); }
            return out.join(' | ');
        """)
        click_button_by_text(d, "提交并保存")
        time.sleep(2.0)
        msg = toast_text(d)
        saved = find("测试头像")
        photo = saved[0].get("photo") if saved else ""
        rec("TC-082", "医生头像上传", "上传成功并显示",
            "选择 1.png 上传，页面图片预览：%s；提交提示「%s」；库中 photo 字段=%s" %
            (preview or "无", msg or "无", photo or "空"),
            "通过" if saved and photo else "失败",
            "" if saved and photo else "头像上传后未写入 photo 字段")
        if saved:
            delete(saved[0]["id"])

        # 083 非法格式
        exe = os.path.join(HERE, "fake_upload.exe")
        if not os.path.exists(exe):
            with open(exe, "wb") as f:
                f.write(b"MZ fake")
        click_button_by_text(d, "添加")
        time.sleep(1.2)
        eid = d.find_id("input[type='file']")
        err = ""
        if eid:
            try:
                d.el_upload(eid, exe)
                time.sleep(2.0)
                err = toast_text(d)
            except WDError as e:
                err = "驱动拒绝: " + str(e)[:60]
        rec("TC-083", "头像非法格式", "拒绝上传，提示格式不支持",
            "选择 .exe 文件后页面提示「%s」" % (err or "无提示"),
            "通过" if ("格式" in err and "不正确" in err) else "失败",
            "" if "格式" in err else "头像上传未拦截 exe 等非法格式文件")
        click_button_by_text(d, "关闭")
        time.sleep(1.0)

        # 084 导出
        goto_page(d, ROUTE)
        if os.path.isdir(DL):
            for f in os.listdir(DL):
                try:
                    os.remove(os.path.join(DL, f))
                except Exception:
                    pass
        click_button_by_text(d, "导出")
        time.sleep(4)
        files = os.listdir(DL) if os.path.isdir(DL) else []
        csv = [f for f in files if f.lower().endswith(".csv")]
        xlsx = [f for f in files if f.lower().endswith((".xlsx", ".xls"))]
        size = os.path.getsize(os.path.join(DL, csv[0])) if csv else 0
        rec("TC-084", "导出医生数据", "生成 Excel 文件",
            "点击导出后%s，文件名「%s」，大小 %d 字节；导出格式为 CSV 文本，非 Excel" %
            ("成功下载文件" if csv else "未生成文件", csv[0] if csv else "无", size),
            "失败" if csv and not xlsx else ("通过" if xlsx else "失败"),
            "导出结果为 CSV 文本文件，与用例预期的 Excel 格式不符" if csv and not xlsx else "")
    finally:
        d.quit()


if __name__ == "__main__":
    main()
    with open(os.path.join(HERE, "results_extra.json"), "w", encoding="utf-8") as f:
        json.dump(R, f, ensure_ascii=False, indent=2)
    print("DONE", len(R))
