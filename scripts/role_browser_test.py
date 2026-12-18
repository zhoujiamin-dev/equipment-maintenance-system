"""Role-specific UI smoke checks for an isolated seed installation."""
import os
from playwright.sync_api import sync_playwright, expect

if not __debug__ or os.getenv("LAB_DISPOSABLE")!="yes":
    raise RuntimeError("Use a disposable demo installation")
base = os.getenv("LAB_WEB","http://localhost:5173")
with sync_playwright() as p:
    browser = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL","chrome"))
    for role in ["admin","viewer"]:
        page = browser.new_page(viewport={"width":1440,"height":960})
        page.goto(base+"/login")
        page.get_by_placeholder("请输入用户名").fill("demo-"+role)
        page.get_by_placeholder("请输入密码").fill("Lab-"+role+"-V2!")
        page.get_by_placeholder("请输入密码").press("Enter")
        page.get_by_text("备件库存",exact=True).first.click()
        page.locator(".el-form .el-select").click()
        page.get_by_role("option").filter(has_text="主轴电机").first.click()
        save = page.get_by_text("新增或更新库存",exact=True)
        if role=="admin":
            page.locator('input[maxlength="80"]').fill("回归测试件")
            page.get_by_role("spinbutton").fill("7")
            save.click()
            expect(page.get_by_text("库存已更新",exact=True)).to_be_visible()
        else:
            expect(save).to_have_count(0)
        expect(page.get_by_text("回归测试件",exact=True)).to_be_visible()
        if role=="viewer":
            page.get_by_text("工单管理",exact=True).first.click()
            expect(page.locator(".work-order-page")).to_be_visible()
            for name in ["新增工单","开始维修","驳回","完成维修","故障辅助分析"]:
                expect(page.get_by_text(name,exact=True)).to_have_count(0)
            page.goto(base+"/ai-analysis")
            expect(page.locator(".diagnosis")).to_be_visible()
        print(role, "OK")
        page.close()
    browser.close()
