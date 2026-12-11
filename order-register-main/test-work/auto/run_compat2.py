# -*- coding: utf-8 -*-
"""复核 TC-295（网络断开提示）与 TC-300（多次刷新一致性）

TC-300 上轮失败原因：基准行数取的是搜索过滤后的 2 行，刷新后过滤条件重置为 28 行；
本轮不带过滤条件取基准，并对比每次刷新后的首行文本。
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_compat as C
import w3c


def main():
    token, s = C.api_token()
    if not token:
        print("登录失败"); return 1
    d = w3c.Driver(port=9652, width=1600, height=900, headless=True)
    try:
        C.auth_setup(d, token, s)
        if not C.goto_doctor(d, token, s):
            C.rec("TC-300", "多次刷新后登录状态与页面数据一致", "登录状态与页面数据一致",
                  "前置失败：医生列表未渲染", "阻塞", "")
            return 0
        base_rows = C.rows(d)
        base_first = d.js("var t=document.querySelector('.ivu-table-tbody tr');return t?t.innerText.replace(/\\s+/g,' ').slice(0,60):'';")
        recs = []
        for _ in range(5):
            d.refresh()
            time.sleep(2.0)
            d.wait_css(".ivu-table", 15)
            time.sleep(0.6)
            first = d.js("var t=document.querySelector('.ivu-table-tbody tr');return t?t.innerText.replace(/\\s+/g,' ').slice(0,60):'';")
            recs.append((C.rows(d), d.js("return localStorage.getItem('accessToken')?1:0;"), first == base_first))
        ok = all(r[0] == base_rows and r[1] == 1 and r[2] for r in recs) and "login" not in d.current_url
        C.rec("TC-300", "多次刷新后登录状态与页面数据一致", "登录状态与页面数据一致",
              "刷新 5 次：(行数,令牌有效,首行数据一致)=%s，基准 %d 行/首行「%s」"
              % (recs, base_rows, base_first[:40]),
              "通过" if ok else "失败", "" if ok else "待登记")

        # ---------- TC-295 严格复核 ----------
        C.goto_doctor(d, None, None)
        C.cdp(d, "Network.enable")
        C.cdp(d, "Network.emulateNetworkConditions",
              {"offline": True, "latency": 0, "downloadThroughput": 0, "uploadThroughput": 0})
        time.sleep(0.5)
        d.js("""var hit=null;document.querySelectorAll('.ivu-menu-item,.ivu-menu-submenu-title')
             .forEach(function(e){if(!hit&&e.innerText.trim()==='医生管理'&&e.offsetParent!==null){hit=e;}});
             if(hit){hit.click();}""")
        time.sleep(2)
        d.js("""var hit=null;document.querySelectorAll('button').forEach(function(b){
             if(!hit&&b.innerText.trim()==='搜索'&&b.offsetParent!==null){hit=b;}});if(hit){hit.click();}""")
        time.sleep(4)
        probes = d.js("""var out=[];
             document.querySelectorAll('.ivu-message-notice-content,.ivu-notice-desc,.ivu-modal-body,.ivu-message,.ivu-notice')
               .forEach(function(e){if(e.innerText.trim()){out.push(e.className+' :: '+e.innerText.trim().slice(0,80));}});
             return out.join(' || ');""")
        fetch_err = d.js("""
             return fetch(location.origin+'/zwz/doctor/getByPage?pageNumber=1&pageSize=1',
               {headers:{'accessToken':localStorage.getItem('accessToken')||''}})
               .then(function(r){return 'HTTP '+r.status;})
               .catch(function(e){return 'FETCH_FAILED:'+e.message;});""")
        time.sleep(3)
        C.cdp(d, "Network.emulateNetworkConditions",
              {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1})
        C.rec("TC-295", "网络断开提示", "给出明确网络错误提示",
              "CDP 置离线后点击菜单并触发搜索：页面提示「%s」；直接 fetch 返回「%s」"
              % (probes[:150] or "无任何提示", str(fetch_err)[:80]),
              "通过" if probes else "失败", "" if probes else "待登记")
    finally:
        try:
            d.quit()
        except Exception:
            pass
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results_compat2.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(C.RESULTS, f, ensure_ascii=False, indent=2)
    print("saved", out)
    return 0


if __name__ == "__main__":
    main()
