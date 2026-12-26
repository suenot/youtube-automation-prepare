#!/usr/bin/env python3
"""Set custom thumbnails on already-uploaded videos and prove that YouTube shows them.

publish.py sometimes reports "thumbnail input not ready; skipping" (the uploader
element mounts late in the details dialog), which leaves the video on an
auto-generated frame. This sets them after the fact, in batch.

    python set_thumbnail.py @marketmaker-cc VIDEO_ID thumb.png [VIDEO_ID thumb.png ...]
    python set_thumbnail.py --check @marketmaker-cc VIDEO_ID thumb.png [...]   (verify only, change nothing)

A click on Save is not proof: YouTube caps custom thumbnails at roughly 10 per
day per channel, and past that the "Build your channel history" modal appears
and the save silently does nothing. So after saving, the page is reloaded, every
thumbnail image Studio shows for the video is downloaded and compared with the
PNG (32x18 grey, mean difference). The video passes only when one of them
matches. Each verified pair writes <png stem>.uploaded.json next to the PNG
(video id, sha256 of the PNG, difference), which the lesson flow gate "uploaded"
reads. Exit code 1 when any video is not verified.

The file input is hidden, so the locator API refuses to touch it (actionability
check never passes). Grab an ElementHandle instead: set_input_files on a handle
works on hidden inputs.
"""
import asyncio
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

from camoufox_session import make_camoufox, prepare_page, log
from channel import select_channel

MATCH_MAX = 0.08   # our cover against YouTube's re-encode: about 0.01-0.03; against an auto frame: 0.15 and more


def is_tall(png: Path) -> bool:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(png)],
                       capture_output=True, text=True)
    w, h = map(int, r.stdout.strip().split(",")[:2])
    return h > w


def grey32(src, tall: bool = False) -> bytes:
    """Decode an image (path or bytes) to 32x18 grey pixels with ffmpeg.

    tall: the cover of a Short. Studio also shows it in the middle of a 16:9 frame, so only the 9:16 middle counts."""
    cut = "crop='min(iw,ih*9/16)':ih," if tall else ""
    args = ["ffmpeg", "-v", "error", "-i", "pipe:0" if isinstance(src, bytes) else str(src),
            "-vf", cut + "scale=32:18,format=gray", "-frames:v", "1", "-f", "rawvideo", "-"]
    r = subprocess.run(args, input=src if isinstance(src, bytes) else None, capture_output=True)
    return r.stdout if r.returncode == 0 and len(r.stdout) == 32 * 18 else b""


def diff(a: bytes, b: bytes) -> float:
    return sum(abs(x - y) for x, y in zip(a, b)) / (255 * len(a)) if a and b else 1.0


THUMB_JS = """(vid) => {
  const inBox = i => i.closest('ytcp-thumbnail-uploader, ytcp-video-thumbnail-editor, ytcp-still-cell, #still-picker, ytcp-video-info');
  return [...new Set([...document.querySelectorAll('img')]
    .filter(i => i.complete && i.naturalWidth > 0)
    .map(i => [i, i.currentSrc || i.src])
    .filter(([i, s]) => s && s.startsWith('http') && (s.includes(vid) || (inBox(i) && s.includes('ytimg'))))
    .map(([, s]) => s))]; }"""


async def shown_thumbs(page, vid: str) -> list[str]:
    """Thumbnail images Studio shows for the video, once they have loaded (up to ~30 s)."""
    for _ in range(10):
        srcs = await page.evaluate(THUMB_JS, vid)
        if srcs:
            return srcs
        await page.wait_for_timeout(3000)
    return []


async def verify(page, vid: str, png: Path, tries: int = 3) -> float | None:
    tall = is_tall(png)
    ref = grey32(png, tall)
    for t in range(tries):
        await page.reload(wait_until="domcontentloaded", timeout=90_000)
        await page.wait_for_timeout(9000)
        best = None
        for src in await shown_thumbs(page, vid):
            try:
                r = await page.request.get(src, timeout=30_000)
                if not r.ok:
                    continue
                d = diff(grey32(await r.body(), tall), ref)
            except Exception:  # noqa: BLE001
                continue
            log(f"  {vid} shown {src.split('?')[0][-40:]} diff {d:.3f}")
            best = d if best is None else min(best, d)
        if best is not None and best <= MATCH_MAX:
            return best
        log(f"  {vid} not verified yet (best diff {best}), try {t + 1}/{tries}")
        await page.wait_for_timeout(20_000)
    return None


def record(vid: str, png: Path, handle: str, d: float) -> None:
    out = png.with_name(png.stem + ".uploaded.json")
    out.write_text(json.dumps({"video_id": vid, "handle": handle, "thumb": png.name,
                               "thumb_sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
                               "diff": round(d, 4), "verified_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")},
                              indent=1), encoding="utf-8")


UPLOADER_JS = """() => {
  const box = document.querySelector('ytcp-thumbnail-uploader');
  const save = document.querySelector('ytcp-button#save');
  return {text: box ? box.innerText : '', pictures: box ? [...box.querySelectorAll('img')].filter(i => i.naturalWidth > 0).length : 0,
          can_save: !!save && save.getAttribute('aria-disabled') !== 'true'}; }"""


def picture_taken(state: dict) -> bool:
    return "Uploading" not in state["text"] and state["pictures"] > 0 and state["can_save"]


async def set_one(page, vid: str, png: Path) -> bool:
    # only the thumbnail field: another file input of the page would take the picture for something else
    el = await page.query_selector("ytcp-thumbnail-uploader input[type='file']")
    if el is None:
        log(f"  {vid} no thumbnail field on the page")
        return False
    await el.set_input_files(str(png))
    for _ in range(30):  # Save pressed while the picture is still on its way saves the page without it
        await page.wait_for_timeout(2000)
        if picture_taken(await page.evaluate(UPLOADER_JS)):
            break
    else:
        log(f"  {vid} the picture was not taken in 60 s")
        return False
    try:
        await page.get_by_role("button", name="Save", exact=True).first.click(timeout=8000)
        await page.get_by_text("Changes saved").first.wait_for(state="visible", timeout=30_000)
    except Exception as e:  # noqa: BLE001
        log(f"  {vid} not saved: {str(e).splitlines()[0][:80]}")
        return False
    log(f"{vid} changes saved")
    return True


async def main(handle: str, pairs: list[tuple[str, Path]], check_only: bool) -> int:
    from youtube_ui import open_video_via_ui
    failed = []
    async with make_camoufox(True) as ctx:
        page = await prepare_page(ctx)
        await select_channel(page, handle=handle)
        for vid, png in pairs:
            try:
                if not await open_video_via_ui(page, vid, log):
                    failed.append(vid); continue
                await page.wait_for_timeout(4000)
                if not check_only and not await set_one(page, vid, png):
                    failed.append(vid)
                else:
                    d = await verify(page, vid, png, tries=2 if check_only else 3)
                    if d is None:
                        failed.append(vid)
                    else:
                        log(f"{vid} THUMBNAIL VERIFIED (diff {d:.3f})")
                        record(vid, png, handle, d)
            except Exception as e:  # noqa: BLE001
                log(f"  {vid} ERROR: {str(e).splitlines()[0][:80]}")
                failed.append(vid)
            if failed and failed[-1] == vid:
                shot = Path(__file__).parent / "debug" / f"thumb_fail_{vid}.png"
                shot.parent.mkdir(exist_ok=True)
                try:  # the thumbnail section sits below the fold: show it, not the description
                    await page.locator("ytcp-thumbnail-uploader, #still-picker").first.scroll_into_view_if_needed(timeout=3000)
                    await page.screenshot(path=str(shot))
                    log(f"  {vid} NOT VERIFIED (screenshot: {shot})")
                except Exception:
                    log(f"  {vid} NOT VERIFIED")
            # leave the edit page so the next video is opened from Content again
            if len(pairs) > 1:
                await page.goto("https://studio.youtube.com", wait_until="domcontentloaded", timeout=60_000)
                await page.wait_for_timeout(4000)
    if failed:
        log(f"failed: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    check_only = bool(args) and args[0] == "--check"
    if check_only:
        args = args[1:]
    if len(args) < 3 or len(args) % 2 == 0:
        sys.exit(__doc__)
    handle, rest = args[0], args[1:]
    pairs = []
    for vid, png in zip(rest[0::2], rest[1::2]):
        p = Path(png).resolve()
        if not p.is_file():
            sys.exit(f"no such thumbnail: {p}")
        pairs.append((vid, p))
    sys.exit(asyncio.run(main(handle, pairs, check_only)))
