# -*- coding: utf-8 -*-
"""核心业务回归自动化脚本（8 条）。

运行：在 06-selenium 目录下执行
    pytest test_core_regression.py -v

定位器说明：
- 登录页定位器在 base.py（已按 login.vue 写好）。
- 内页（科室/医生/放号/预约/我的挂号）定位器已按 front/src/views/doctor/*.vue 的
  iview 渲染结构填写，用「按钮文字」做定位（normalize-space），对 iview 的 class
  名变动不敏感。跑之前仍建议 F12 核对一次，并把定位/运行截图存到 ../03-evidence/。

数据依赖（重要）：
- test_05 放号依赖医生列表至少有一条数据；
- test_07 预约依赖 test_05 刚放的号（或库里存在 order_flag=0 的号源）；
- test_08 取消依赖 test_07 刚生成的订单。
  反复重跑前请重置数据（重新放号 / 清空测试订单），否则 07/08 会因
  「无可用号源 / 无订单」而失败。
"""
import time

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from base import get_driver, login, BASE_URL


# 各页面直达路径（登录后动态路由已注册，可直接跳转）
PAGE = {
    "departments": "/hospitalSubjectTwo/hospitalSubject",  # 科室管理
    "doctors": "/doctorTwo/zwzDoctor",                     # 医生管理
    "push_order": "/doctorTwo/pushOrder",                  # 医生放号
    "book": "/orderNumberTwo/guaOrder",                    # 预约挂号
    "my_order": "/orderNumberTwo/myOrder",                 # 我的挂号
}


@pytest.fixture(scope="function")
def driver():
    d = get_driver()
    yield d
    d.quit()


def wait_visible(d, locator, timeout=10):
    return WebDriverWait(d, timeout).until(EC.visibility_of_element_located(locator))


def wait_message(d, text, timeout=8):
    """等待 iview Message 提示出现（如「放号成功」「挂号成功」「取消成功」）。"""
    return WebDriverWait(d, timeout).until(
        EC.presence_of_element_located(
            (By.XPATH, f'//*[contains(@class,"ivu-message")][contains(.,"{text}")]')
        )
    )


def goto(d, path):
    """登录后直接跳转到目标页面（hash 路由）。"""
    d.get(BASE_URL + "/#" + path)
    time.sleep(2)  # 等待动态路由与页面组件加载；若偶发 404 可适当调大
    return d


def btn(d, text, index=1):
    """按按钮文字定位（iview Button 渲染后文字在 button 内，normalize-space 匹配）。"""
    return d.find_element(By.XPATH, f'(//button[normalize-space(.)="{text}"])[{index}]')


def modal_by_title(d, title, timeout=10):
    """定位标题为 title 的 ivue 弹窗。"""
    xpath = (f'//div[contains(@class,"ivu-modal")]'
             f'[.//div[contains(@class,"ivu-modal-header-inner")][normalize-space(.)="{title}"]]')
    return WebDriverWait(d, timeout).until(EC.visibility_of_element_located((By.XPATH, xpath)))


# 1. 管理员登录
def test_01_admin_login(driver):
    login(driver, "admin", "123456")
    assert "home" in driver.current_url


# 2. 患者登录
def test_02_patient_login(driver):
    login(driver, "user1", "123456")
    assert "home" in driver.current_url


# 3. 管理员查看科室
def test_03_admin_view_departments(driver):
    login(driver, "admin", "123456")
    goto(driver, PAGE["departments"])
    table = wait_visible(driver, (By.CSS_SELECTOR, ".ivu-table"))
    assert "科室名称" in table.text  # 表头出现「科室名称」，说明科室列表已加载


# 4. 管理员查看医生
def test_04_admin_view_doctors(driver):
    login(driver, "admin", "123456")
    goto(driver, PAGE["doctors"])
    table = wait_visible(driver, (By.CSS_SELECTOR, ".ivu-table"))
    assert "医生姓名" in table.text


# 5. 管理员放号
def test_05_admin_add_scheduling(driver):
    login(driver, "admin", "123456")
    goto(driver, PAGE["push_order"])
    wait_visible(driver, (By.CSS_SELECTOR, ".ivu-table"))
    btn(driver, "放号").click()  # 第一行医生的「放号」按钮
    modal = modal_by_title(driver, "医生放号")
    num = modal.find_element(By.CSS_SELECTOR, ".ivu-input-number-input")
    num.clear()
    num.send_keys("1")           # 放号个数=1（日期默认今天、时段默认上午）
    btn(driver, "确认放号").click()
    wait_message(driver, "放号成功")


# 6. 患者搜索医生
def test_06_patient_search_doctor(driver):
    login(driver, "user1", "123456")
    goto(driver, PAGE["book"])
    wait_visible(driver, (By.CSS_SELECTOR, ".ivu-table"))
    search = driver.find_element(By.CSS_SELECTOR, 'input[placeholder="医生姓名"]')
    search.clear()
    search.send_keys(Keys.ENTER)  # 回车触发搜索（留空 = 查询全部）
    table = wait_visible(driver, (By.CSS_SELECTOR, ".ivu-table"))
    assert "医生姓名" in table.text


# 7. 患者预约
def test_07_patient_book_order(driver):
    login(driver, "user1", "123456")
    goto(driver, PAGE["book"])
    wait_visible(driver, (By.CSS_SELECTOR, ".ivu-table"))
    btn(driver, "挂号").click()  # 第一行医生的「挂号」→ 打开「查询医生放号情况」弹窗
    modal_by_title(driver, "查询医生放号情况")
    # 弹窗内「预约情况」列为「挂号」的按钮，对应 order_flag=0 的号源
    book = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable(
            (By.XPATH, '//div[contains(@class,"ivu-modal")]'
                       '[.//div[contains(@class,"ivu-modal-header-inner")][normalize-space(.)="查询医生放号情况"]]'
                       '//button[normalize-space(.)="挂号"]')
        )
    )
    book.click()
    # $Modal.confirm 确认预约 → 点「确定」
    ok = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, ".ivu-modal-confirm-footer .ivu-btn-primary"))
    )
    ok.click()
    wait_message(driver, "挂号成功")


# 8. 患者查看/取消挂号
def test_08_patient_cancel_order(driver):
    login(driver, "user1", "123456")
    goto(driver, PAGE["my_order"])
    wait_visible(driver, (By.CSS_SELECTOR, ".ivu-table"))
    btn(driver, "取消点我").click()  # 「挂号状态=正常」的行里才有「取消点我」
    ok = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, ".ivu-modal-confirm-footer .ivu-btn-primary"))
    )
    ok.click()
    wait_message(driver, "取消成功")
