#!/usr/bin/env python3
"""Drop "(Day N)" / "(Lesson N)" from the titles of a channel in one Studio session.

    python retitle.py @channel titles.json plan.json            (list only, writes the plan)
    python retitle.py @channel titles.json plan.json --apply    (rename what the plan says)

titles.json: {"day": [16 titles], "lesson": [17 titles]}. A long video gets the title
of its number; a Short keeps its own title without the number.
"""
import asyncio
import json
import re
import sys

from camoufox_session import make_camoufox, prepare_page, log
from channel import resolve_channel_id, select_channel
from edit_details import edit_one

NUMBER = re.compile(r"\s*\((day|lesson|день|урок) (\d+)\)\s*$", re.I)
ROWS = """() => [...document.querySelectorAll('ytcp-video-row')].map(r => {
  const a = r.querySelector('a[href*="/video/"]'), t = r.querySelector('#video-title');
  return a && t ? [a.getAttribute('href').split('/')[2], t.innerText.trim()] : null; }).filter(Boolean)"""


def new_title(old, tab, titles):
    m = NUMBER.search(old)
    if not m:
        return None
    if tab == "short":
        return old[:m.start()]
    kind = "day" if m.group(1).lower() in ("day", "день") else "lesson"
    return titles[kind][int(m.group(2)) - 1]


async def list_tab(page, cid, tab):
    await page.goto(f"https://studio.youtube.com/channel/{cid}/videos/{tab}", wait_until="domcontentloaded",
                    timeout=90_000)
    await page.wait_for_selector("ytcp-video-row", timeout=60_000)
    seen = {}
    for _ in range(20):
        await page.wait_for_timeout(4000)
        rows = await page.evaluate(ROWS)
        fresh = [r for r in rows if r[0] not in seen]
        seen.update(rows)
        nxt = page.locator("#navigate-after").first
        if not fresh or not await nxt.count() or await nxt.get_attribute("aria-disabled") == "true":
            break
        await nxt.click()
    return seen


async def main(handle, titles_path, plan_path, apply):
    titles = json.load(open(titles_path, encoding="utf-8"))
    async with make_camoufox(True) as ctx:
        page = await prepare_page(ctx)
        active = await select_channel(page, handle=handle)
        cid = await resolve_channel_id(page, handle)
        if not cid or active != cid:
            log(f"ABORT: on channel {active}, wanted {cid}")
            return 3
        if not apply:
            plan = []
            for tab in ("upload", "short"):
                rows = await list_tab(page, cid, tab)
                log(f"{tab}: {len(rows)} videos")
                for vid, old in rows.items():
                    new = new_title(old, tab, titles)
                    if new:
                        plan.append({"id": vid, "tab": tab, "old": old, "title": new})
            json.dump(plan, open(plan_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            log(f"RESULT: {len(plan)} to rename")
            return 0
        plan = json.load(open(plan_path, encoding="utf-8"))
        failed = 0
        for item in plan:
            if item.get("done"):
                continue
            meta = {"title": item["title"], "description": "", "tags": []}
            try:
                item["done"] = await asyncio.wait_for(edit_one(page, item["id"], meta), timeout=240)
            except Exception as e:  # noqa: BLE001
                log(f"  {item['id']} ERROR: {str(e).splitlines()[0][:80] if str(e) else type(e).__name__}")
                item["done"] = False
            json.dump(plan, open(plan_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            failed = 0 if item["done"] else failed + 1
            if failed == 3:
                log("ABORT: three failures in a row")
                break
            await page.goto("https://studio.youtube.com", wait_until="domcontentloaded", timeout=60_000)
            await page.wait_for_timeout(3000)
        left = [i["id"] for i in plan if not i.get("done")]
        log(f"RESULT: {len(plan) - len(left)}/{len(plan)} renamed, left: {' '.join(left)}")
        return 1 if left else 0


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--apply"]
    if len(a) != 3:
        sys.exit(__doc__)
    sys.exit(asyncio.run(main(*a, "--apply" in sys.argv)))
