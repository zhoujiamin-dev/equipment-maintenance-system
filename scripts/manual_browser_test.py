"""Exercise the manual workflow in the demo deployment."""
import os
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect

if not __debug__ or os.getenv("LAB_DISPOSABLE")!="yes":
    raise RuntimeError("Use a disposable demo installation")
with sync_playwright() as p:
    browser=p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL","chrome"))
    page=browser.new_page(viewport={"width":1440,"height":960})
    page.set_default_timeout(12000)
    page.goto(os.getenv("LAB_WEB","http://localhost:5173")+"/login")
    page.get_by_placeholder("请输入用户名").fill("demo-worker")
    page.get_by_placeholder("请输入密码").fill("Lab-worker-V2!")
    page.get_by_placeholder("请输入密码").press("Enter")
    page.get_by_text("工单管理",exact=True).first.click()
    page.get_by_text("新增工单",exact=True).click()
    form=page.locator(".work-order-form")
    form.locator(".el-select").click()
    page.get_by_role("option").filter(has_text="EM-V2-P").first.click()
    title="手工回归-"+uuid4().hex[:8]
    form.get_by_placeholder("例如：设备异常噪音排查").fill(title)
    page.get_by_text("确认新增",exact=True).click()
    row=page.locator("tr").filter(has_text=title).first
    row.get_by_text("开始维修",exact=True).click()
    page.once("dialog",lambda prompt: prompt.accept("测试已核验"))
    row.get_by_text("完成维修",exact=True).click()
    expect(row).to_contain_text("已完成")
    expect(row).to_contain_text("测试已核验")
    print("Manual creation, start and completion OK")
    browser.close()
