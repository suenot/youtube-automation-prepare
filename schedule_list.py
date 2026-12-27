#!/usr/bin/env python3
"""Schedule a list of private videos and Shorts in one Studio session.

    schedule_list.py @channel CHANNEL_ID plan.json [--only ID ...] [--dry-run]

plan.json:
    {"timezone": "New York",
     "videos": [{"id": "abc", "kind": "short", "date": "2026-12-28", "time": "4:00 PM"}]}

"kind" is the tab of Studio's Content list that holds the video: "video" or
"short". The row is found by video id, never by position. After saving, the tab
is read again: the row must say Scheduled, and its text goes back into the plan
as "studio". A video that is already scheduled is skipped. The run stops at the
first video that fails, so a broken Studio dialog cannot spoil the whole list.
"""
import argparse
import asyncio
import json
import sys

from camoufox_session import make_camoufox, prepare_page, log, shot
from channel import select_channel
import row_publish as rp
import schedule_video as sv

TAB = {"video": "upload", "short": "short"}

ROW_TEXT = """vid => {
  const walk = (n, out) => { for (const e of n.querySelectorAll('*')) { if (e.shadowRoot) walk(e.shadowRoot, out); out.push(e); } };
  const all = []; walk(document, all);
  const a = all.find(e => e.tagName === 'A' && (e.getAttribute('href') || '').includes('/video/' + vid + '/'));
  let r = a;
  while (r && r.tagName !== 'YTCP-VIDEO-ROW') r = r.parentElement || (r.getRootNode() && r.getRootNode().host);
  return r ? r.innerText.trim().replace(/\\s*\\n+\\s*/g, ' | ') : null;
}"""


def load_plan(path):
    """Read the plan and refuse one that Studio could not carry out."""
    plan = json.load(open(path, encoding="utf-8"))
    if not plan.get("timezone"):
        raise ValueError("the plan names no timezone")
    seen = set()
    for item in plan["videos"]:
        if item["kind"] not in TAB:
            raise ValueError(f"{item['id']}: kind must be video or short")
        if item["id"] in seen:
            raise ValueError(f"{item['id']} is in the plan twice")
        seen.add(item["id"])
        sv.display_date(item["date"])
        sv.display_time(item["time"])
    return plan


async def open_tab(page, channel_id, kind):
    await page.goto(f"https://studio.youtube.com/channel/{channel_id}/videos/{TAB[kind]}",
                    wait_until="domcontentloaded", timeout=60_000)
    await page.wait_for_selector("ytcp-video-row", timeout=60_000)
    await page.wait_for_timeout(3000)


async def open_dialog(page, vid, pos):
    for attempt in range(4):
        await rp.click_at(page, pos)
        try:
            await page.get_by_text("Save or publish", exact=True).wait_for(timeout=5000)
            return
        except Exception:
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(800)
            pos = await rp.find_row(page, vid) or pos
    await shot(page, "list_nodialog", True)
    raise RuntimeError(f"{vid}: the visibility dialog did not open")


async def schedule(page, channel_id, item, zone, dry_run):
    vid = item["id"]
    await open_tab(page, channel_id, item["kind"])
    pos = await rp.find_row(page, vid)
    if not pos:
        raise RuntimeError(f"{vid}: no such row in the {item['kind']} tab")
    if pos["state"] == "Scheduled":
        item["studio"] = await page.evaluate(ROW_TEXT, vid)
        log(f"  {vid} is already scheduled: {item['studio'][-60:]}")
        return
    if pos["state"] != "Private":
        raise RuntimeError(f"{vid}: expected Private, the row says {pos['state']}")
    await open_dialog(page, vid, pos)
    await sv.open_schedule(page)
    await rp.set_zone(page, zone)
    await sv.choose_date(page, sv.display_date(item["date"]))
    await sv.fill_time(page, sv.display_time(item["time"]))
    await shot(page, f"list_{vid}_filled", True)
    log(f"  {vid} filled: {await sv.schedule_values(page)} {zone}")
    if dry_run:
        await page.keyboard.press("Escape")
        return
    await rp.press(page, "Schedule")
    await page.wait_for_timeout(5000)
    for label in ("Close", "Done"):
        button = page.get_by_role("button", name=label, exact=True)
        if await button.count() and await button.first.is_visible():
            await button.first.click()
            await page.wait_for_timeout(1500)
    await open_tab(page, channel_id, item["kind"])
    after = await rp.find_row(page, vid)
    if not after or after["state"] != "Scheduled":
        await shot(page, f"list_{vid}_after", True)
        raise RuntimeError(f"{vid}: the row says {after and after['state']}, not Scheduled")
    item["studio"] = await page.evaluate(ROW_TEXT, vid)
    log(f"SCHEDULED {vid}: {item['date']} {item['time']} {zone}")


async def run(args):
    plan = load_plan(args.plan)
    todo = [v for v in plan["videos"] if not v.get("studio") and (not args.only or v["id"] in args.only)]
    async with make_camoufox(True) as ctx:
        page = await prepare_page(ctx)
        await page.goto("https://studio.youtube.com/", wait_until="domcontentloaded", timeout=60_000)
        await page.wait_for_timeout(6000)
        await select_channel(page, args.channel_id, args.channel_handle)
        for item in todo:
            await schedule(page, args.channel_id, item, plan["timezone"], args.dry_run)
            if not args.dry_run:
                with open(args.plan, "w", encoding="utf-8") as out:
                    json.dump(plan, out, ensure_ascii=False, indent=1)
                    out.write("\n")
    log(f"RESULT: {len(todo)}/{len(todo)} {'filled, not saved' if args.dry_run else 'scheduled'}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("channel_handle")
    parser.add_argument("channel_id")
    parser.add_argument("plan")
    parser.add_argument("--only", nargs="*", default=[], metavar="ID")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        asyncio.run(run(args))
    except (RuntimeError, ValueError) as exc:
        log(f"ERROR: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
