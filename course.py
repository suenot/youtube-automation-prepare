#!/usr/bin/env python3
"""Create a YouTube course (a playlist of type "course") from existing videos, in order.

Studio: Create > New course > title, description, language, Add videos.
Videos are picked in the picker by their exact title, in the order given, so the
course order is the watching order (Day 1 first).

    course.py @marketmaker-cc --spec course_en.json [--dry-run]
    course.py @marketmaker-cc --fix-order PLxxxx --order Manual --spec course_en.json
        # existing course: Manual order, then videos moved into the spec order
    course.py @marketmaker-ru --update PLxxxx --spec course_ru.json
        # existing course: retype title and description from the spec

spec JSON: {"title": ..., "description": ..., "language": "English",
            "visibility": "Private",   # optional: Public, Unlisted or Private; Studio's default is Public
            "videos": [{"id": "...", "title": "..."}, ...]}   # watching order

--dry-run fills everything and stops before the final Create (screenshots in debug/).
Never creates a second course with the same title: it looks at Content > Playlists first.
"""
import argparse
import asyncio
import json
import sys

from camoufox_session import make_camoufox, prepare_page, log, shot
from channel import select_channel
from publish import STUDIO, _same_field_text

WALK = """const walk=(n,o)=>{for(const e of n.querySelectorAll('*')){if(e.shadowRoot)walk(e.shadowRoot,o);o.push(e);}};
const all=[];walk(document,all);
const norm=s=>(s||'').trim().replace(/\\s+/g,' ');"""

JS_LEAVES = "() => {" + WALK + """
  return all.filter(e=>e.offsetParent!==null&&e.children.length===0&&norm(e.textContent)).map(e=>norm(e.textContent)); }"""

# Find the picker row of a video (by the video id in its thumbnail URL, else by its
# title with dashes and spaces normalised), return its checkbox state and centre.
JS_ROW = "v => {" + WALK + """
  const key = s => norm(s).replace(/[\\u2010-\\u2015\\u2212]/g, '-').replace(/\\u00a0/g, ' ').toLowerCase();
  const head = all.find(e => e.tagName === 'H1' && norm(e.textContent) === 'Add videos');
  if (!head) return {found: false, why: 'no picker'};
  // the picker dialog = nearest ancestor of its heading that holds several checkboxes
  const isCb = e => e.tagName === 'YTCP-CHECKBOX-LIT' || e.getAttribute('role') === 'checkbox';
  let dlg = head, inside = [];
  for (let i = 0; i < 15 && dlg; i++) {
    dlg = dlg.parentElement || (dlg.getRootNode && dlg.getRootNode().host);
    if (!dlg) break;
    inside = []; walk(dlg, inside);
    if (inside.filter(isCb).length >= 5) break;
  }
  if (!dlg) return {found: false, why: 'no picker box'};
  let start = null, how = '';
  const img = inside.find(e => e.tagName === 'IMG' && (e.src || '').includes('/' + v.id + '/'));
  if (img) { start = img; how = 'id'; }
  if (!start) {
    const want = key(v.title);
    start = inside.find(e => e.children.length === 0 && e.offsetParent !== null && key(e.textContent) === want);
    if (start) how = 'title';
  }
  if (!start) return {found: false, why: 'no row'};
  let row = start, cb = null;
  for (let i = 0; i < 8 && row && !cb; i++) {
    row = row.parentElement || (row.getRootNode && row.getRootNode().host);
    if (!row) break;
    const box = []; walk(row, box);
    cb = box.find(e => e.tagName === 'YTCP-CHECKBOX-LIT' || e.getAttribute('role') === 'checkbox');
  }
  if (!cb) return {found: true, checkbox: false, how, why: 'no checkbox near ' + how};
  cb.scrollIntoView({block: 'center'});
  const b = cb.getBoundingClientRect();
  const checked = cb.getAttribute('aria-checked') === 'true' || cb.hasAttribute('checked');
  return {found: true, checkbox: true, checked, how, x: b.x + b.width / 2, y: b.y + b.height / 2};
}"""

# Titles listed in the "Videos to add" panel, top to bottom (for the order check).
JS_TOADD = "() => {" + WALK + """
  const lab = all.find(e => e.children.length === 0 && norm(e.textContent) === 'Videos to add' && e.offsetParent !== null);
  if (!lab) return [];
  const lx = lab.getBoundingClientRect().x - 5;
  return all.filter(e => e.children.length === 0 && e.offsetParent !== null && norm(e.textContent) &&
      e.getBoundingClientRect().x >= lx && e.getBoundingClientRect().y > lab.getBoundingClientRect().bottom)
    .sort((a, b) => a.getBoundingClientRect().y - b.getBoundingClientRect().y).map(e => norm(e.textContent));
}"""


async def existing_titles(page, cid):
    await page.goto(f"{STUDIO}/channel/{cid}/content/playlists", wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_timeout(9000)
    return await page.evaluate(JS_LEAVES)


async def open_new_course(page):
    await page.get_by_role("button", name="Create").first.click(timeout=15000)
    await page.wait_for_timeout(2000)
    await page.get_by_text("New course", exact=True).last.click()
    await page.get_by_text("Create a new course", exact=True).last.wait_for(state="visible", timeout=20000)
    await page.wait_for_timeout(2000)


async def fill_text(page, label, text):
    """Type into a course dialog field with real key events, then read it back.

    The empty field re-renders on its first input and puts the caret back at the
    start, so text typed in one go ends up with its first chunk last. Type one
    character, let it settle, move to the end, then type the rest.
    """
    box = page.get_by_role("textbox", name=label).last
    for attempt in range(3):
        await box.click()
        await page.wait_for_timeout(400)
        await page.keyboard.press("Meta+A")
        await page.keyboard.press("Delete")
        # Enter (a new line) also sends the caret back to the start, so jump to
        # the end before every chunk.
        lines = []
        for i, line in enumerate(text[1:].split("\n")):
            if i:
                lines.append("\n")
            if line:
                lines.append(line)
        for chunk in [text[0]] + lines:
            if chunk == "\n":
                await page.keyboard.press("Enter")
            else:
                await page.keyboard.type(chunk, delay=0)
            await page.wait_for_timeout(500)
            await page.keyboard.press("Meta+ArrowDown")
            await page.keyboard.press("End")
        await page.wait_for_timeout(800)
        await page.evaluate("() => document.activeElement && document.activeElement.blur()")
        await page.wait_for_timeout(800)
        got = await box.inner_text()
        if _same_field_text(got, text):
            return
        log(f"  {label}: attempt {attempt + 1} reads {got.strip()[:60]!r}...{got.strip()[-40:]!r}")
    await shot(page, "course_nofill", True)
    raise RuntimeError(f"{label}: text did not land")


async def pick_language(page, language, tries=40):
    """Click the exact language in the open dropdown. A slow Studio fills the
    list some seconds after the click, so look again until it is there."""
    opt = page.locator("tp-yt-paper-item").filter(has_text=language)
    for _ in range(tries):
        for i in range(await opt.count()):
            o = opt.nth(i)
            if (await o.inner_text()).strip() == language:
                await o.scroll_into_view_if_needed()
                await o.click()
                await page.wait_for_timeout(1000)
                return
        await page.wait_for_timeout(500)
    raise RuntimeError(f"language {language!r} not in the list")


async def set_language(page, language):
    await page.get_by_text("Select", exact=True).last.click()
    await pick_language(page, language)


async def set_visibility(page, visibility):
    """Studio makes a new course public unless told otherwise."""
    trig = page.locator("ytcp-dropdown-trigger").filter(has_text="Visibility").last
    if (await trig.inner_text()).strip().endswith(visibility):
        return
    await trig.click()
    await page.wait_for_timeout(1500)
    opt = page.locator("tp-yt-paper-item").filter(has_text=visibility)
    for i in range(await opt.count()):
        o = opt.nth(i)
        if await o.is_visible() and (await o.inner_text()).strip().split("\n")[0] == visibility:
            await o.click()
            await page.wait_for_timeout(1000)
            break
    if not (await trig.inner_text()).strip().endswith(visibility):
        await shot(page, "course_novisibility", True)
        raise RuntimeError(f"visibility {visibility!r} was not set")


async def pick_videos(page, videos):
    await page.get_by_text("Add videos", exact=True).last.click()
    await page.get_by_role("heading", name="Add videos").last.wait_for(state="visible", timeout=20000)
    await page.wait_for_timeout(4000)
    for v in videos:
        st = await page.evaluate(JS_ROW, v)
        if not st.get("found") or not st.get("checkbox"):
            await shot(page, "course_norow", True)
            raise RuntimeError(f"row not found in picker ({st.get('why')}): {v['title']!r} ({v['id']})")
        if not st["checked"]:
            await page.wait_for_timeout(500)
            st = await page.evaluate(JS_ROW, v)
            await page.mouse.click(st["x"], st["y"])
            await page.wait_for_timeout(900)
            st = await page.evaluate(JS_ROW, v)
            if not st["checked"]:
                await shot(page, "course_nocheck", True)
                raise RuntimeError(f"checkbox did not turn on: {v['title']!r}")
        log(f"  picked {v['id']} by {st.get('how')}  {v['title'][:60]}")
    toadd = await page.evaluate(JS_TOADD)
    log("TO ADD " + json.dumps(toadd, ensure_ascii=False))
    if len(toadd) != len(videos):
        log(f"  WARN panel shows {len(toadd)} rows, expected {len(videos)} (titles may be cut)")
    await shot(page, "course_picked", True)
    await page.get_by_role("button", name="Done", exact=True).last.click()
    await page.wait_for_timeout(3000)


async def run(args):
    spec = json.load(open(args.spec, encoding="utf-8"))
    videos = spec["videos"]
    async with make_camoufox(not args.headed) as ctx:
        page = await prepare_page(ctx)
        await page.goto(STUDIO, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(5000)
        await select_channel(page, handle=args.channel_handle)
        await page.wait_for_timeout(3000)
        cid = page.url.rstrip("/").split("/channel/")[1].split("/")[0]
        leaves = await existing_titles(page, cid)
        if spec["title"] in leaves:
            raise RuntimeError(f"a playlist or course titled {spec['title']!r} already exists")
        await page.goto(f"{STUDIO}/channel/{cid}", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(5000)
        await open_new_course(page)
        await fill_text(page, "Add title", spec["title"])
        await fill_text(page, "Add description", spec["description"])
        if spec.get("visibility"):
            await set_visibility(page, spec["visibility"])
        await set_language(page, spec["language"])
        await pick_videos(page, videos)
        leaves = await page.evaluate(JS_LEAVES)
        order = [t for t in leaves if t in {v["title"] for v in videos}]
        log("DIALOG ORDER " + json.dumps(order, ensure_ascii=False))
        await shot(page, "course_filled", True)
        if args.dry_run:
            log("DRY RUN: stop before Create")
            return
        btn = page.get_by_role("button", name="Create", exact=True).last
        if await btn.is_disabled():
            raise RuntimeError("Create button disabled")
        await btn.click()
        await page.wait_for_timeout(8000)
        await shot(page, "course_created", True)
        log("URL " + page.url)
        pid = page.url.split("/playlist/")[1].split("/")[0] if "/playlist/" in page.url else None
        if pid:
            log("COURSE ID " + pid)
            await set_default_order(page, pid, "Manual")
            await reorder(page, pid, [v["id"] for v in videos], spec["language"])
        else:
            log("WARN no playlist id in URL: set the order with --fix-order")
        leaves = await existing_titles(page, cid)
        log(f"RESULT {args.channel_handle}: course listed={spec['title'] in leaves}")


async def set_default_order(page, pid, order="Manual"):
    """A new course defaults to "Date published (newest)": last lesson first,
    scheduled lessons after the published ones. "Date added" does not help
    either (all videos are added at once), so courses use Manual + reorder.
    """
    await page.goto(f"{STUDIO}/playlist/{pid}/edit", wait_until="domcontentloaded", timeout=60000)
    await page.get_by_text("Default video order", exact=True).last.wait_for(state="visible", timeout=30000)
    await page.wait_for_timeout(3000)
    trig = page.locator("ytcp-dropdown-trigger").filter(has_text="Default video order").last
    if order in (await trig.inner_text()):
        log(f"  order already {order!r}")
        return
    await trig.click()
    await page.wait_for_timeout(1500)
    await page.locator("tp-yt-paper-item").filter(has_text=order).last.click()
    await page.wait_for_timeout(1500)
    if order not in (await trig.inner_text()):
        await shot(page, "course_noorder", True)
        raise RuntimeError(f"default order did not change to {order!r}")
    save = page.get_by_role("button", name="Save", exact=True).last
    await save.click()
    await page.wait_for_timeout(5000)
    await page.reload(wait_until="domcontentloaded")
    await page.get_by_text("Default video order", exact=True).last.wait_for(state="visible", timeout=30000)
    await page.wait_for_timeout(3000)
    trig = page.locator("ytcp-dropdown-trigger").filter(has_text="Default video order").last
    if order not in (await trig.inner_text()):
        await shot(page, "course_noorder", True)
        raise RuntimeError("default order not saved")
    log(f"  default order saved: {order!r}")


# a playlist of Shorts only is a grid of covers with /shorts/ links, not a list of rows
JS_ORDER = """() => [...document.querySelectorAll('ytd-playlist-video-renderer, ytd-rich-item-renderer')].map(r => {
  const a = r.querySelector('a#video-title, a[href*="watch?v="], a[href*="/shorts/"]');
  const m = a && a.href.match(/(?:v=|shorts.)([\\w-]{11})/);
  return m ? m[1] : null; }).filter(Boolean)"""


async def reorder_on_youtube(page, pid, ids):
    """Manual order: send each video to the bottom, Day 1 first, then check.

    The Add videos picker does not keep the click order (a new course came out
    10..1, 11..16), so the order is set here on the public playlist page.
    """
    url = f"https://www.youtube.com/playlist?list={pid}"
    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_timeout(7000)
    if await page.evaluate(JS_ORDER) == ids:
        log("  order already right")
        return
    # Sending every video to the bottom in spec order gives the spec order, so a
    # failed step is simply retried; the final read-back is the real check.
    for vid in ids:
        for attempt in range(3):
            row = page.locator("ytd-playlist-video-renderer").filter(
                has=page.locator(f'a#video-title[href*="v={vid}"]')).first
            await row.scroll_into_view_if_needed()
            await page.wait_for_timeout(600)
            btn = row.locator("ytd-menu-renderer button[aria-label='Action menu'], ytd-menu-renderer yt-icon-button#button").last
            box = await btn.bounding_box()
            if box:
                await page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                await page.wait_for_timeout(1200)
                item = page.locator("ytd-menu-service-item-renderer, tp-yt-paper-item, yt-list-item-view-model").filter(
                    has_text="Move to bottom").last
                try:
                    await item.click(timeout=8000)
                    await page.wait_for_timeout(2500)
                    log(f"  moved to bottom: {vid}")
                    break
                except Exception:
                    pass
            await shot(page, f"course_move_fail_{attempt}", True)
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(1500)
            if attempt == 1:
                await page.reload(wait_until="domcontentloaded")
                await page.wait_for_timeout(7000)
        else:
            raise RuntimeError(f"could not move {vid} to the bottom")
    await page.reload(wait_until="domcontentloaded")
    await page.wait_for_timeout(7000)
    got = await page.evaluate(JS_ORDER)
    log("ORDER " + ",".join(got))
    if got != ids:
        await shot(page, "course_badorder", True)
        raise RuntimeError("order on the playlist page differs from the spec")
    log("  order verified")


async def set_playlist_language(page, pid, language):
    """Details page: Language > Title and description, then Save and read back."""
    await page.goto(f"{STUDIO}/playlist/{pid}/edit", wait_until="domcontentloaded", timeout=60000)
    await page.get_by_text("Default video order", exact=True).last.wait_for(state="visible", timeout=30000)
    await page.wait_for_timeout(3000)
    trig = page.locator("ytcp-dropdown-trigger").filter(has_text="Title and description").last
    if (await trig.inner_text()).strip().endswith(language):
        return
    await trig.click()
    await pick_language(page, language)
    await page.get_by_role("button", name="Save", exact=True).last.click()
    await page.wait_for_timeout(5000)
    await page.reload(wait_until="domcontentloaded")
    await page.get_by_text("Default video order", exact=True).last.wait_for(state="visible", timeout=30000)
    await page.wait_for_timeout(3000)
    trig = page.locator("ytcp-dropdown-trigger").filter(has_text="Title and description").last
    if not (await trig.inner_text()).strip().endswith(language):
        await shot(page, "course_nolang", True)
        raise RuntimeError(f"playlist language not saved as {language!r}")
    log(f"  playlist language: {language}")


async def reorder(page, pid, ids, language):
    """youtube.com edits a playlist only in the viewer's UI language (English
    here): "This is how your playlist looks in American English. Switch to
    Russian to make changes." So a non-English course is switched to English
    for the reorder and switched back right after, even when the reorder fails.
    """
    if language == "English":
        await reorder_on_youtube(page, pid, ids)
        return
    await set_playlist_language(page, pid, "English")
    try:
        await reorder_on_youtube(page, pid, ids)
    finally:
        try:
            await set_playlist_language(page, pid, language)
        except Exception as e:      # the course must not stay in English
            log(f"  language not switched back ({e}); trying once more")
            await set_playlist_language(page, pid, language)


async def update_details(page, pid, spec):
    """Details page: retype title and description from the spec, Save, read back."""
    await page.goto(f"{STUDIO}/playlist/{pid}/edit", wait_until="domcontentloaded", timeout=60000)
    await page.get_by_text("Default video order", exact=True).last.wait_for(state="visible", timeout=30000)
    await page.wait_for_timeout(3000)
    await fill_text(page, "Add title", spec["title"])
    await fill_text(page, "Add description", spec["description"])
    save = page.get_by_role("button", name="Save", exact=True).last
    if await save.is_disabled():
        log("  details already match the spec")
        return
    await save.click()
    await page.wait_for_timeout(5000)
    await page.reload(wait_until="domcontentloaded")
    await page.get_by_text("Default video order", exact=True).last.wait_for(state="visible", timeout=30000)
    await page.wait_for_timeout(3000)
    for label, want in (("Add title", spec["title"]), ("Add description", spec["description"])):
        got = await page.get_by_role("textbox", name=label).last.inner_text()
        if not _same_field_text(got, want):
            await shot(page, "course_noupdate", True)
            raise RuntimeError(f"{label} not saved")
    log(f"  details saved: {spec['title']!r}")


async def update(args):
    spec = json.load(open(args.spec, encoding="utf-8"))
    async with make_camoufox(not args.headed) as ctx:
        page = await prepare_page(ctx)
        await page.goto(STUDIO, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(5000)
        await select_channel(page, handle=args.channel_handle)
        await page.wait_for_timeout(3000)
        await update_details(page, args.update, spec)


async def fix_order(args):
    async with make_camoufox(not args.headed) as ctx:
        page = await prepare_page(ctx)
        await page.goto(STUDIO, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(5000)
        await select_channel(page, handle=args.channel_handle)
        await page.wait_for_timeout(3000)
        await set_default_order(page, args.fix_order, args.order)
        await shot(page, "course_order", True)
        if args.order == "Manual" and args.spec:
            spec = json.load(open(args.spec, encoding="utf-8"))
            await reorder(page, args.fix_order, [v["id"] for v in spec["videos"]], spec["language"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("channel_handle")
    p.add_argument("--spec")
    p.add_argument("--fix-order", metavar="PLAYLIST_ID", help="only set the default order of an existing course")
    p.add_argument("--update", metavar="PLAYLIST_ID", help="retype title and description of an existing course from --spec")
    p.add_argument("--order", default="Manual", help="Default video order label for --fix-order")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--headed", action="store_true")
    args = p.parse_args()
    try:
        if args.update and args.spec:
            asyncio.run(update(args))
        elif args.fix_order:
            asyncio.run(fix_order(args))  # with --order Manual --spec: also reorders
        elif args.spec:
            asyncio.run(run(args))
        else:
            p.error("--spec or --fix-order is required")
    except (RuntimeError, ValueError) as exc:
        log(f"ERROR: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
