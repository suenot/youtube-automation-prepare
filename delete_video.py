#!/usr/bin/env python3
"""Delete a video from a channel, permanently.

    python delete_video.py @suenot VIDEO_ID [VIDEO_ID ...]

This removes the video for good — YouTube offers no undo. It exists to clean up
duplicates a failed-then-retried upload left behind; check that the id is the
copy you mean to lose before running it.

Driven from the video's own edit page (Options → Delete forever) rather than the
content list, which needs row scraping through shadow DOM.
"""
import argparse
import asyncio
import sys
import time

from camoufox_session import make_camoufox, prepare_page, log, shot
from channel import resolve_channel_id, select_channel
import youtube_ui as ui

STUDIO_VIDEO = "https://studio.youtube.com/video/{vid}/edit"


TITLE = "#title-textarea #textbox"
MENU_BUTTON = "ytcp-icon-button#overflow-menu-button"
MENU_ENTRY = "tp-yt-paper-item[role=menuitem]"
# What Studio shows, on the video's own channel, for a video that is gone.
GONE_TEXT = "Oops, something went wrong"


async def open_menu(page, menu) -> bool:
    # On current headless Camoufox, page.mouse.click() can block forever on the
    # Polymer overflow control. The component-level click handler bypasses the
    # occasionally wedged trusted-input channel; the confirmation that follows
    # is the normal one.
    try:
        await menu.first.evaluate("el => el.click()")
        return True
    except Exception:
        pass
    try:
        await menu.first.click(timeout=6_000, force=True)
        return True
    except Exception:
        return await ui.mouse_click(page, menu.first)


async def click_delete_entry(page, menu, timeout_s: float = 45) -> bool:
    """Open the Options menu and press its "Delete" entry.

    Studio fills the menu when it likes, so the entry gets a deadline, not a
    fixed pause. The menu is opened again when none of its entries is visible.
    """
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if not await open_menu(page, menu):
            return False
        for _ in range(10):
            await page.wait_for_timeout(800)
            entries = page.locator(MENU_ENTRY)
            seen = False
            for i in range(await entries.count()):
                entry = entries.nth(i)
                try:
                    if not await entry.is_visible():
                        continue
                    seen = True
                    # The entry is plain "Delete"; "Delete forever" is the
                    # confirm button inside the dialog it opens.
                    if (await entry.inner_text()).strip() == "Delete":
                        await entry.click(timeout=6_000, force=True)
                        return True
                except Exception:
                    continue
            if time.time() >= deadline:
                break
        if seen:
            # The menu is complete and has no such entry. Close it, or the next
            # click on the button would only toggle it.
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(800)
    return False


async def press_confirm(page, timeout_s: float = 20) -> bool:
    """Press the confirm button once Studio enables it."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        for label in ("Delete forever", "Delete video", "Delete"):
            btn = page.locator(
                f"ytcp-button:has-text('{label}'), button:has-text('{label}')")
            for i in range(await btn.count()):
                el = btn.nth(i)
                try:
                    if not await el.is_visible() or not await el.is_enabled():
                        continue
                except Exception:
                    continue
                try:
                    await el.click(timeout=6_000, force=True)
                    return True
                except Exception:
                    if await ui.mouse_click(page, el):
                        return True
        await page.wait_for_timeout(700)
    return False


async def after_delete(page, timeout_s: float = 60):
    """True: the video is gone. False: it is still there. None: not known.

    A missing title alone proves nothing, a slow page has none either.
    """
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if await page.locator(TITLE).count() > 0:
            return False
        if GONE_TEXT in (await page.evaluate("() => document.body.innerText") or ""):
            return True
        await page.wait_for_timeout(1000)
    return None


async def delete_one(page, vid: str, debug: bool = True) -> bool:
    await page.goto(STUDIO_VIDEO.format(vid=vid), wait_until="domcontentloaded",
                    timeout=60_000)
    await page.wait_for_timeout(7000)
    await ui.dismiss_overlays(page)

    title_el = await ui.first_present(page, [TITLE], 60000)
    if title_el is None:
        log(f"  {vid}: edit page did not load (wrong channel?)")
        return False
    title = (await title_el.inner_text()).strip()
    log(f"  {vid}: {title[:70]!r}")

    if await ui.first_present(page, [MENU_BUTTON], 30000) is None:
        log(f"  {vid}: no Options menu")
        return False
    if not await click_delete_entry(page, page.locator(MENU_BUTTON)):
        log(f"  {vid}: no 'Delete' entry in the Options menu")
        await shot(page, f"delete_{vid}_menu", debug)
        return False

    # The confirm dialog requires ticking "I understand..." before its button
    # becomes usable.
    box = await ui.first_present(
        page, ["ytcp-checkbox-lit", "tp-yt-paper-checkbox"], 15000)
    await page.wait_for_timeout(1500)
    if box is not None:
        try:
            await box.click(timeout=6_000, force=True)
        except Exception:
            await ui.mouse_click(page, box)
        await page.wait_for_timeout(800)
    await shot(page, f"delete_{vid}_confirm", debug)

    if not await press_confirm(page):
        log(f"  {vid}: could not press the confirm button")
        return False
    await page.wait_for_timeout(6000)

    # Confirm by reloading the edit page.
    await page.goto(STUDIO_VIDEO.format(vid=vid), wait_until="domcontentloaded",
                    timeout=60_000)
    await page.wait_for_timeout(6000)
    gone = await after_delete(page)
    await shot(page, f"delete_{vid}_after", debug)
    log(f"  {vid}: " + {True: "DELETED", False: "STILL THERE",
                        None: "NOT CONFIRMED, look at the Content list"}[gone])
    return gone is True


async def main(args) -> int:
    failed = []
    async with make_camoufox(args.headless) as ctx:
        page = await prepare_page(ctx)
        active = await select_channel(page, handle=args.channel_handle)
        wanted = await resolve_channel_id(page, args.channel_handle)
        if wanted and active != wanted:
            log(f"ABORT: on channel {active}, wanted {wanted}")
            return 3
        for vid in args.video_ids:
            if not await delete_one(page, vid, args.debug):
                failed.append(vid)
    log(f"RESULT: {len(args.video_ids) - len(failed)}/{len(args.video_ids)} deleted")
    return 0 if not failed else 1


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("channel_handle")
    p.add_argument("video_ids", nargs="+")
    p.add_argument("--headless", action="store_true")
    p.add_argument("--debug", action="store_true", default=True)
    return p.parse_args(argv)


if __name__ == "__main__":
    sys.exit(asyncio.run(main(parse_args())))