#!/usr/bin/env python3
"""List the newest videos of a channel in YouTube Studio (id, title, visibility, duration): python list_videos.py CHANNEL_ID @handle [N]"""
import asyncio, json, sys
from camoufox_session import make_camoufox, prepare_page, log
from channel import select_channel

async def main():
    cid = sys.argv[1]; handle = sys.argv[2]; n = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    async with make_camoufox(True) as ctx:
        page = await prepare_page(ctx)
        await page.goto("https://studio.youtube.com/", wait_until="domcontentloaded")
        await page.wait_for_timeout(6000)
        await select_channel(page, cid, handle)
        await page.goto("https://studio.youtube.com/channel/UC/videos/upload", wait_until="domcontentloaded", timeout=120000)
        try:
            await page.wait_for_selector("ytcp-video-row", timeout=60000)
        except Exception:
            pass
        await page.wait_for_timeout(2000)
        rows = await page.evaluate("""(n) => [...document.querySelectorAll('ytcp-video-row')].slice(0, n).map(r => {
            const a = r.querySelector('a[href*="/video/"]');
            const t = r.querySelector('#video-title');
            const vis = r.querySelector('.cell-body.visibility, [class*="visibility"]');
            const dur = r.querySelector('.ytcp-thumbnail-overlay-time-status-renderer, [class*="time-status"]');
            return {href: a ? a.getAttribute('href') : null, title: t ? t.innerText.trim() : null, vis: vis ? vis.innerText.trim().replace(/\\n/g,' ') : null, dur: dur ? dur.innerText.trim() : null, text: r.innerText.trim().replace(/\\n+/g,' | ').slice(0,160)};
        })""", n)
        if not rows: await page.screenshot(path="/private/tmp/claude-501/s/282550869870/scratchpad/lv_empty.png"); print("URL", page.url)
        print(json.dumps(rows, ensure_ascii=False, indent=1))
asyncio.run(main())
