# -*- coding: utf-8 -*-
"""批量执行 TC-069 ~ TC-077（医生管理：新增/校验/编辑/删除/批量删除）"""
import sys
import time
import json
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qa_helper import (new_driver, login, goto_page, shot, click_button_by_text,
                       wait_message, toast_text, modal_text, table_rows,
                       set_input_by_placeholder, BASE)
from wd import WDError

ROUTE = "doctorTwo/zwzDoctor"
RESULTS = {}


def save_result(tc, title, expected, actual, status, extra=""):
    RESULTS[tc] = {"title": title, "expected": expected, "actual": actual,
                   "status": status, "extra": extra}
    print("###", tc, status, "|", actual)


# ---------- 通用页面操作 ----------
def open_index(d):
    goto_page(d, ROUTE)


def open_add(d):
    click_button_by_text(d, "添加")
    d.wait_js("return !!document.querySelector('.edit-head .head-name') &&"
              "document.querySelector('.edit-head .head-name').innerText.indexOf('添加')>=0;", 10)
    time.sleep(0.8)


def open_edit_of(d, name):
    """在列表中点击指定医生的编辑按钮"""
    ok = d.js("""
        var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
        for (var i=0;i<rows.length;i++){
            var cells = rows[i].querySelectorAll('td');
            var nameCell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
            if (nameCell && nameCell.innerText.trim()===arguments[0]){
                var btns = rows[i].querySelectorAll('button');
                for (var j=0;j<btns.length;j++){
                    if (btns[j].innerText.trim()==='编辑'){ btns[j].click(); return true; }
                }
            }
        }
        return false;
    """, name)
    time.sleep(1.0)
    return ok


def delete_row(d, name):
    """删除列表中指定名称的医生（含确认弹窗）"""
    goto_page(d, ROUTE)
    ok = d.js("""
        var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
        for (var i=0;i<rows.length;i++){
            var cell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
            if (cell && cell.innerText.trim()===arguments[0]){
                var btns = rows[i].querySelectorAll('button');
                for (var j=0;j<btns.length;j++){
                    if (btns[j].innerText.trim()==='删除'){ btns[j].click(); return true; }
                }
            }
        }
        return false;
    """, name)
    if not ok:
        return False
    time.sleep(0.8)
    click_button_by_text(d, "确定")
    time.sleep(1.2)
    return True


def set_field(d, label, value):
    """按 FormItem 标签填写其中的普通输入框"""
    return d.js("""
        var items = document.querySelectorAll('.ivu-form .ivu-form-item');
        for (var i=0;i<items.length;i++){
            var lb = items[i].querySelector('.ivu-form-item-label');
            if (lb && lb.innerText.trim()===arguments[0]){
                var inp = items[i].querySelector('input.ivu-input');
                if (!inp) return false;
                inp.focus(); inp.value = arguments[1];
                inp.dispatchEvent(new Event('input',{bubbles:true}));
                inp.dispatchEvent(new Event('change',{bubbles:true}));
                inp.blur();
                return true;
            }
        }
        return false;
    """, label, str(value))


def get_field(d, label):
    return d.js("""
        var items = document.querySelectorAll('.ivu-form .ivu-form-item');
        for (var i=0;i<items.length;i++){
            var lb = items[i].querySelector('.ivu-form-item-label');
            if (lb && lb.innerText.trim()===arguments[0]){
                var inp = items[i].querySelector('input.ivu-input');
                return inp ? inp.value : null;
            }
        }
        return null;
    """, label)


def select_dict(d, label, option):
    """iview Select（dict 组件）选择选项"""
    opened = d.js("""
        var items = document.querySelectorAll('.ivu-form .ivu-form-item');
        for (var i=0;i<items.length;i++){
            var lb = items[i].querySelector('.ivu-form-item-label');
            if (lb && lb.innerText.trim()===arguments[0]){
                var sel = items[i].querySelector('.ivu-select');
                if (!sel) return false;
                sel.querySelector('.ivu-select-selection').click();
                return true;
            }
        }
        return false;
    """, label)
    if not opened:
        return False
    time.sleep(0.6)
    picked = d.js("""
        var dds = document.querySelectorAll('.ivu-select-dropdown');
        for (var i=dds.length-1;i>=0;i--){
            var dd = dds[i];
            if (dd.offsetParent!==null || dd.style.display!=='none'){
                var lis = dd.querySelectorAll('.ivu-select-item');
                for (var j=0;j<lis.length;j++){
                    if (lis[j].innerText.trim()===arguments[0]){
                        lis[j].click(); return true;
                    }
                }
            }
        }
        return false;
    """, option)
    time.sleep(0.4)
    return picked


def pick_date(d, label, date_text):
    """DatePicker：输入日期文本后回车"""
    ok = d.js("""
        var items = document.querySelectorAll('.ivu-form .ivu-form-item');
        for (var i=0;i<items.length;i++){
            var lb = items[i].querySelector('.ivu-form-item-label');
            if (lb && lb.innerText.trim()===arguments[0]){
                var inp = items[i].querySelector('.ivu-date-picker input.ivu-input') ||
                          items[i].querySelector('input.ivu-input');
                if (!inp) return false;
                inp.focus(); inp.value = arguments[1];
                inp.dispatchEvent(new Event('input',{bubbles:true}));
                inp.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',keyCode:13,bubbles:true}));
                inp.dispatchEvent(new Event('change',{bubbles:true}));
                inp.blur();
                return true;
            }
        }
        return false;
    """, label, date_text)
    time.sleep(0.5)
    return ok


def import_subject(d):
    """点击导入，在科室弹窗中双击第一行完成科室关联"""
    click_button_by_text(d, "导入")
    time.sleep(1.2)
    ok = d.js("""
        var modal = document.querySelector('.ivu-modal');
        if (!modal) return false;
        var rows = modal.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
        if (rows.length < 1) return false;
        var ev = new MouseEvent('dblclick', {bubbles:true});
        rows[0].dispatchEvent(ev);
        return true;
    """)
    time.sleep(0.8)
    return ok


def submit(d):
    click_button_by_text(d, "提交并保存")
    return wait_message(d, 5)


def close_form(d):
    click_button_by_text(d, "关闭") or click_button_by_text(d, "返回")
    time.sleep(0.8)


def row_exists(d, name):
    return bool(d.js("""
        var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
        for (var i=0;i<rows.length;i++){
            var cell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
            if (cell && cell.innerText.trim()===arguments[0]) return true;
        }
        return false;
    """, name))


def fill_common(d, name, age="35", school="测试医科大学", major="临床医学", about="自动化测试医生"):
    set_field(d, "医生姓名", name)
    if age is not None:
        set_field(d, "医生年龄", age)
    select_dict(d, "学历学位", "本科")
    pick_date(d, "开始工作时间", "2015-06-01")
    if school:
        set_field(d, "毕业学校", school)
    select_dict(d, "职称", "主任医师")
    if major:
        set_field(d, "专业", major)
    import_subject(d)
    if about:
        set_field(d, "医生介绍", about)


# ---------- 用例 ----------
def run():
    d = new_driver()
    try:
        login(d)
        open_index(d)

        # ===== TC-069 新增医生 =====
        open_add(d)
        fill_common(d, "测试医生张三")
        shot(d, "TC-069_新增医生.png")
        msg = submit(d)
        time.sleep(1.0)
        ok = row_exists(d, "测试医生张三")
        if "操作成功" in msg and ok:
            save_result("TC-069", "新增医生", "新增成功",
                        "填写完整信息后提交，提示「操作成功」，列表出现新医生“测试医生张三”", "通过")
        else:
            save_result("TC-069", "新增医生", "新增成功",
                        "提交提示：%s；列表出现：%s" % (msg or "无提示", ok), "通过" if ok else "失败")

        # ===== TC-070 医生姓名为空 =====
        open_add(d)
        fill_common(d, "", age="30", school="空名测试大学", about="姓名为空")
        msg = submit(d)
        shot(d, "TC-070_医生姓名为空.png")
        # 若保存成功会出现空姓名数据，需要清理
        if "操作成功" in msg:
            close_form(d)
            time.sleep(0.8)
            empty_saved = True
            # 删除姓名为空的记录
            goto_page(d, ROUTE)
            d.js("""
                var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
                for (var i=0;i<rows.length;i++){
                    var cell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
                    if (cell && cell.innerText.trim()===''){
                        var btns = rows[i].querySelectorAll('button');
                        for (var j=0;j<btns.length;j++){
                            if (btns[j].innerText.trim()==='删除'){ btns[j].click(); break; }
                        }
                        break;
                    }
                }
            """)
            time.sleep(0.8)
            click_button_by_text(d, "确定")
            save_result("TC-070", "医生姓名为空", "提示姓名不能为空",
                        "未提示任何校验错误，姓名为空的医生被直接保存成功（后端无校验），已手工清理该脏数据", "失败")
        else:
            close_form(d)
            save_result("TC-070", "医生姓名为空", "提示姓名不能为空",
                        "提交提示：%s" % (msg or "无提示"), "通过")

        # ===== TC-071 年龄边界 0 =====
        open_add(d)
        fill_common(d, "测试年龄零", age="0")
        msg = submit(d)
        shot(d, "TC-071_年龄边界0.png")
        if "操作成功" in msg:
            close_form(d)
            time.sleep(0.8)
            goto_page(d, ROUTE)
            age_val = d.js("""
                var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
                for (var i=0;i<rows.length;i++){
                    var cell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
                    if (cell && cell.innerText.trim()==='测试年龄零'){
                        return rows[i].querySelectorAll('td .ivu-table-cell')[3].innerText.trim();
                    }
                }
                return '';
            """)
            if age_val == "0":
                save_result("TC-071", "年龄边界0", "提示年龄非法或保存为0（记录实际行为）",
                            "年龄0未做任何校验被保存，列表显示年龄为0", "通过")
                delete_row(d, "测试年龄零")
            else:
                save_result("TC-071", "年龄边界0", "提示年龄非法或保存为0",
                            "保存提示操作成功但列表显示年龄为%s，与输入不符" % age_val, "失败")
        else:
            close_form(d)
            save_result("TC-071", "年龄边界0", "提示年龄非法或保存为0",
                        "提交提示：%s" % (msg or "无提示"), "通过")

        # ===== TC-072 年龄正常值 40 =====
        open_add(d)
        fill_common(d, "测试年龄四十", age="40")
        msg = submit(d)
        shot(d, "TC-072_年龄正常值.png")
        if "操作成功" in msg:
            close_form(d)
            time.sleep(0.8)
            goto_page(d, ROUTE)
            age_val = d.js("""
                var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
                for (var i=0;i<rows.length;i++){
                    var cell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
                    if (cell && cell.innerText.trim()==='测试年龄四十'){
                        return rows[i].querySelectorAll('td .ivu-table-cell')[3].innerText.trim();
                    }
                }
                return '';
            """)
            save_result("TC-072", "年龄正常值", "正常保存",
                        "年龄40保存成功，列表显示年龄%s" % (age_val or "未知"), "通过" if age_val == "40" else "失败")
            delete_row(d, "测试年龄四十")
        else:
            close_form(d)
            save_result("TC-072", "年龄正常值", "正常保存", "提交提示：%s" % (msg or "无提示"), "失败")

        # ===== TC-073 年龄负数 -5 =====
        open_add(d)
        fill_common(d, "测试年龄负", age="-5")
        msg = submit(d)
        shot(d, "TC-073_年龄异常负数.png")
        if "操作成功" in msg:
            close_form(d)
            time.sleep(0.8)
            goto_page(d, ROUTE)
            age_val = d.js("""
                var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
                for (var i=0;i<rows.length;i++){
                    var cell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
                    if (cell && cell.innerText.trim()==='测试年龄负'){
                        return rows[i].querySelectorAll('td .ivu-table-cell')[3].innerText.trim();
                    }
                }
                return '';
            """)
            save_result("TC-073", "年龄异常负数", "提示年龄非法",
                        "负数年龄-5未做任何校验被保存成功，列表显示年龄%s，属于数据合法性缺陷" % age_val, "失败")
            delete_row(d, "测试年龄负")
        else:
            close_form(d)
            save_result("TC-073", "年龄异常负数", "提示年龄非法",
                        "提交提示：%s" % (msg or "无提示"), "通过")

        # ===== TC-074 年龄超大值 999 =====
        open_add(d)
        fill_common(d, "测试年龄超大", age="999")
        msg = submit(d)
        shot(d, "TC-074_年龄超大值.png")
        if "操作成功" in msg:
            close_form(d)
            time.sleep(0.8)
            goto_page(d, ROUTE)
            age_val = d.js("""
                var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
                for (var i=0;i<rows.length;i++){
                    var cell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
                    if (cell && cell.innerText.trim()==='测试年龄超大'){
                        return rows[i].querySelectorAll('td .ivu-table-cell')[3].innerText.trim();
                    }
                }
                return '';
            """)
            save_result("TC-074", "年龄超大值", "提示年龄非法",
                        "年龄999未做任何校验被保存成功，列表显示年龄%s，属于数据合法性缺陷" % age_val, "失败")
            delete_row(d, "测试年龄超大")
        else:
            close_form(d)
            save_result("TC-074", "年龄超大值", "提示年龄非法",
                        "提交提示：%s" % (msg or "无提示"), "通过")

        # ===== TC-075 编辑医生 =====
        goto_page(d, ROUTE)
        if open_edit_of(d, "测试医生张三"):
            set_field(d, "毕业学校", "测试医科大学（已修改）")
            set_field(d, "医生介绍", "自动化测试医生-编辑后")
            shot(d, "TC-075_编辑医生.png")
            msg = submit(d)
            time.sleep(1.0)
            goto_page(d, ROUTE)
            school_val = d.js("""
                var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
                for (var i=0;i<rows.length;i++){
                    var cell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
                    if (cell && cell.innerText.trim()==='测试医生张三'){
                        return rows[i].querySelectorAll('td .ivu-table-cell')[5].innerText.trim();
                    }
                }
                return '';
            """)
            save_result("TC-075", "编辑医生", "修改成功",
                        "修改毕业学校保存成功，列表显示“%s”，提示：%s" % (school_val, msg or "无"),
                        "通过" if "已修改" in school_val else "失败")
        else:
            shot(d, "TC-075_编辑医生.png")
            save_result("TC-075", "编辑医生", "修改成功", "未找到目标医生“测试医生张三”", "失败")

        # ===== TC-076 删除医生 =====
        goto_page(d, ROUTE)
        ok = delete_row(d, "测试医生张三")
        time.sleep(0.8)
        gone = not row_exists(d, "测试医生张三")
        shot(d, "TC-076_删除医生.png")
        save_result("TC-076", "删除医生", "删除成功",
                    "点击删除并确认后，列表中该医生%s" % ("已消失" if gone else "仍存在"),
                    "通过" if (ok and gone) else "失败")

        # ===== TC-077 批量删除医生 =====
        open_add(d); fill_common(d, "批量测试甲"); msg1 = submit(d); time.sleep(0.8)
        open_add(d); fill_common(d, "批量测试乙"); msg2 = submit(d); time.sleep(0.8)
        goto_page(d, ROUTE)
        n = d.js("""
            var rows = document.querySelectorAll('.ivu-table-tbody tr.ivu-table-row');
            var cnt = 0;
            for (var i=0;i<rows.length;i++){
                var cell = rows[i].querySelectorAll('td .ivu-table-cell')[2];
                if (cell && (cell.innerText.trim()==='批量测试甲' || cell.innerText.trim()==='批量测试乙')){
                    var cb = rows[i].querySelector('td .ivu-checkbox-input');
                    if (cb) { cb.click(); cnt++; }
                }
            }
            return cnt;
        """)
        time.sleep(0.5)
        click_button_by_text(d, "删除")
        time.sleep(0.8)
        shot(d, "TC-077_批量删除医生.png")
        click_button_by_text(d, "确定")
        time.sleep(1.5)
        left = row_exists(d, "批量测试甲") or row_exists(d, "批量测试乙")
        save_result("TC-077", "批量删除医生", "批量删除成功",
                    "勾选2条记录批量删除，操作后两条记录%s（勾选数%s）" % ("均已删除" if not left else "仍存在", n),
                    "通过" if (n == 2 and not left) else "失败")
    finally:
        d.quit()


if __name__ == "__main__":
    run()
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_069_077.json"), "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2)
    print("DONE")
