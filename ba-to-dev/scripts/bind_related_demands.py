#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
bind_related_demands.py — 科技平台需求详情页「关联需求」自动双向绑定
==================================================================
用法：
  python bind_related_demands.py R2612310019 R2612080034

实现口径（2026-12-31 实证）：
  1. 复用 epic-create 的登录态（SESSION_FILE）与缓存 Chromium 回退；
  2. 打开源需求详情页，展开 #relevanceDemand 区块，监听原生
     POST /api/demand-service/demandsub/queryDemandsubLink 响应做幂等判断；
  3. 未绑定时：在「按需求编号模糊查询」填目标需求号 → 点「查 询」→
     弹窗「需求列表」目标行点「绑 定」，底层调用
     POST /api/demand-service/demandsub/addDemandsubLink
     （parentDemandId=源, sunDemandId=目标, userName/userId=当前登录人）；
  4. 平台自动双向写入反向关联记录，两侧「关联需求」列表均可见并可「解除绑定」。
  注意：裸 fetch queryDemandsubLink 会报 403（无鉴权 token），须走浏览器原生请求。
"""
import asyncio
import os
import sys
import json

sys.path.insert(0, "/Users/wujin/.workbuddy/skills/epic-create/scripts")
import create_epic as ce


async def bind_related(source, target):
    exe = ce.find_cached_chromium()
    async with ce.async_playwright() as p:
        browser = await p.chromium.launch(headless=True, executable_path=exe) if exe else await p.chromium.launch(headless=True)
        storage = ce.SESSION_FILE if os.path.exists(ce.SESSION_FILE) else None
        context = await browser.new_context(storage_state=storage)
        page = await context.new_page()

        link_rows = []
        api_calls = []

        async def on_resp(resp):
            url = resp.url
            if "queryDemandsubLink" in url:
                try:
                    d = json.loads(await resp.text())
                    link_rows.clear()
                    link_rows.extend(d.get("data") or [])
                except Exception:
                    pass
            elif "addDemandsubLink" in url or "deleteDemandsubLink" in url:
                try:
                    api_calls.append((resp.request.post_data, await resp.text()))
                except Exception:
                    pass

        page.on("response", lambda r: asyncio.create_task(on_resp(r)))
        await ce.ensure_login(context, page)
        await page.goto(ce.DEMAND_DETAIL_URL_TEMPL.format(source), wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)

        link = page.locator('#relevanceDemand a:has-text("展开")')
        if await link.count():
            await link.first.click(timeout=5000)
            await asyncio.sleep(1.5)

        existing = {r.get("parentDemandId") for r in link_rows} | {r.get("sunDemandId") for r in link_rows}
        if target in existing:
            print(f"ℹ️ {source} 与 {target} 已存在关联需求记录，跳过绑定")
            await browser.close()
            return True

        await page.locator('#relevanceDemand input[placeholder*="按需求编号模糊查询"]').fill(target)
        await page.locator('#relevanceDemand button:has-text("查 询")').click()
        await asyncio.sleep(2.5)

        row = page.locator(f'.ant-modal tr:has-text("{target}")')
        if not await row.count():
            print(f"❌ 弹窗未查到目标需求 {target}")
            await browser.close()
            return False
        await row.locator('button:has-text("绑 定"), button:has-text("绑定")').first.click()
        await asyncio.sleep(2)

        confirm = page.locator('.ant-modal-confirm-btns button:has-text("确 定"), .ant-modal-confirm-btns button:has-text("确定")')
        if await confirm.count():
            await confirm.first.click()
            await asyncio.sleep(2)

        ok = any('"code":200' in resp.replace(" ", "") for _, resp in api_calls)
        if ok:
            print(f"✅ 绑定成功：{source} ↔ {target}（平台自动双向写入）")
            for req, resp in api_calls:
                print("  API:", (req or "")[:300])
                print("  RESP:", resp[:300])
        else:
            print(f"⚠️ 未捕获到 200 回执，请到平台页面核对：{source} ↔ {target}")
        await browser.close()
        return ok


async def main():
    if len(sys.argv) < 3:
        print("用法: python bind_related_demands.py <源需求号> <目标需求号>")
        sys.exit(2)
    ok = await bind_related(sys.argv[1].strip(), sys.argv[2].strip())
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    asyncio.run(main())
