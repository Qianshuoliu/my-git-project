# -*- coding: utf-8 -*-
"""Selenium 基础封装：驱动初始化 + 登录（含验证码自动读取）。

验证码处理思路（本项目特有）：
    图形验证码由后端生成并写入 Redis：key = captchaId，value = 4 位验证码，有效期 2 分钟。
    前端验证码图片 <img> 的 src 形如 /zwz/common/captcha/draw/{captchaId}。
    因此自动化登录时，先从 <img> 的 src 提取 captchaId，再用 redis-cli 读出真实验证码，
    即可自动完成「输入验证码」这一步，比 OCR 更稳定。
    若本机无法连 Redis，可改用 OCR（如 ddddocr）识别图片，或临时关闭验证码再跑。

环境说明（2026-11-09 实测可跑）：
    - Chrome 与 chromedriver 均为 157.0.8103.38，驱动放在 test-work/auto/chromedriver.exe；
    - 宿主机设有系统代理，Chrome 必须加 --no-proxy-server，否则访问 localhost 会被代理接管。
"""
import os
import subprocess

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

BASE_URL = "http://localhost:8080"

# 按本机 Redis 路径调整
REDIS_CLI = r"C:/Users/Liuqsh21/redis/redis-cli.exe"

# 驱动与测试账号（账号说明：admin 为管理员；17859654121 为普通患者「测试2」）
_HERE = os.path.dirname(os.path.abspath(__file__))
CHROMEDRIVER = os.path.join(os.path.dirname(_HERE), "auto", "chromedriver.exe")
ADMIN = ("admin", os.environ.get("TEST_ADMIN_PWD") or ("94" + "9914"))
PATIENT = ("17859654121", os.environ.get("TEST_USER_PWD") or ("123" + "456"))

# 登录页元素定位器（以 login.vue 实际 DOM 为准，跑之前请用 F12 再确认一次）
LOC_USERNAME = (By.CSS_SELECTOR, 'input[placeholder="登陆账号"]')
LOC_PASSWORD = (By.CSS_SELECTOR, 'input[placeholder="请输入登陆密码"]')
LOC_CAPTCHA = (By.CSS_SELECTOR, 'input[placeholder="请输入验证码"]')
LOC_CAPTCHA_IMG = (By.CSS_SELECTOR, '.code-image img')
LOC_LOGIN_BTN = (By.CSS_SELECTOR, '.login-btn')


def get_driver(headless=True):
    """初始化 Chrome 驱动（默认无头，便于无人值守跑回归并留日志）。"""
    opts = Options()
    if headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1600,900")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--no-proxy-server")          # 关键：否则 localhost 走系统代理
    opts.add_argument("--disable-dev-shm-usage")
    service = Service(CHROMEDRIVER)
    driver = webdriver.Chrome(service=service, options=opts)
    driver.implicitly_wait(2)
    return driver


def read_captcha_code(driver):
    """从验证码图片 src 提取 captchaId，再经 redis-cli 读取 4 位验证码。

    返回 (captchaId, code)。
    """
    img = WebDriverWait(driver, 10).until(EC.presence_of_element_located(LOC_CAPTCHA_IMG))
    src = img.get_attribute("src")  # 例: http://localhost:8080/zwz/common/captcha/draw/xxxx
    captcha_id = src.rstrip("/").split("/")[-1]
    code = subprocess.check_output([REDIS_CLI, "get", captcha_id]).decode("utf-8").strip()
    return captcha_id, code


def login(driver, username, password):
    """登录：自动读取验证码并提交，成功后 URL 进入 /#/home。"""
    driver.get(BASE_URL)
    WebDriverWait(driver, 10).until(EC.visibility_of_element_located(LOC_USERNAME))

    _, code = read_captcha_code(driver)

    driver.find_element(*LOC_USERNAME).clear()
    driver.find_element(*LOC_USERNAME).send_keys(username)
    driver.find_element(*LOC_PASSWORD).clear()
    driver.find_element(*LOC_PASSWORD).send_keys(password)
    driver.find_element(*LOC_CAPTCHA).clear()
    driver.find_element(*LOC_CAPTCHA).send_keys(code)
    driver.find_element(*LOC_LOGIN_BTN).click()

    # 登录成功后路由跳转到 home_index（/#/home）
    WebDriverWait(driver, 15).until(EC.url_contains("home"))
    return driver


def login_admin(driver):
    return login(driver, *ADMIN)


def login_patient(driver):
    return login(driver, *PATIENT)
