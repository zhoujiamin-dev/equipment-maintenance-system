"""Real browser regression on a disposable deployment, creates one order."""
import os
from playwright.sync_api import sync_playwright

assert os.environ["LAB_DISPOSABLE"] == "yes"
with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL","chrome"),headless=True)
    page=browser.new_page(viewport={"width":1440,"height":960})
    page.set_default_timeout(40000)
    page.on("pageerror", lambda e: print(type(e).__name__))
    try:
        page.goto(os.getenv("LAB_WEB","http://localhost:5173")+"/login")
        page.get_by_placeholder("请输入用户名").fill(os.environ["LAB_USERNAME"])
        page.get_by_placeholder("请输入密码").fill(os.environ["LAB_PASSWORD"])
        page.get_by_placeholder("请输入密码").press("Enter")
        page.get_by_text("智能诊断",exact=True).first.click()
        page.locator(".diagnosis .el-select").click()
        page.get_by_role("option").filter(has_text=os.environ["LAB_EQUIPMENT"]).first.click()
        def send(text):
            page.locator(".diagnosis textarea").fill(text)
            page.locator(".diagnosis footer button").click()
        send("先查设备档案和维修历史，如果发现滤网故障才查库存")
        page.locator(".progress").filter(has_text="计划").wait_for()
        page.get_by_text("已跳过库存查询",exact=False).first.wait_for()
        print("Conditional plan and skipped stock query OK")
        send("设备异常振动并伴随温度升高")
        page.get_by_text("请补充具体异常",exact=False).first.wait_for()
        send("电机负载运行持续30分钟")
        page.get_by_text("生成工单草稿",exact=True).click()
        page.get_by_text("确认创建",exact=True).click()
        link=page.get_by_text("查看工单 #",exact=False)
        link.wait_for()
        print(link.inner_text())
        link.click()
        page.locator(".el-message-box").wait_for()
        print(page.locator(".el-message-box").inner_text()[:150])
    except Exception:
        print(page.locator("body").inner_text()[-500:])
        raise
    finally:
        browser.close()
