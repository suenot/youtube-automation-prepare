# youtube-automation-prepare

Publish a finished video to **YouTube** by driving **YouTube Studio** through an
anti-detect **Camoufox** browser session — **no Data API, no OAuth, no API keys**.
It reuses a logged-in YouTube session (its own persistent Camoufox profile),
handles the "Verify it's you" gate, selects the target channel, pre-checks the
video length against the unverified-channel limit, and verifies the upload
actually published.

<p align="center">
  <img src="assets/video-publisher_comic.png" alt="youtube-automation-prepare — publish to YouTube through a browser session, no API keys" width="820">
</p>

## 🏭 The Content Factory

youtube-automation-prepare is the **final stage (4)** of an automated pipeline that turns a
**blog article into a published YouTube video** — no API keys, driven end-to-end
through logged-in browser sessions (Camoufox) and local media tooling.

| # | Stage | Repo | What it does |
|---|-------|------|--------------|
| 1 | Generate | [gaia](https://github.com/suenot/gaia) | Drive NotebookLM / Gemini / Flow from a logged-in session → audio overview + slide deck |
| 2 | Build | [video-maker](https://github.com/suenot/video-maker) | Audio narration + slide-deck PDF → synced MP4 (+ SRT, thumbnail) |
| 3 | Describe | [youtube-automation-metadata](https://github.com/suenot/youtube-automation-metadata) | Video + article → YouTube title / description / tags / chapter timestamps |
| **4** | **Publish** | **[youtube-automation-prepare](https://github.com/suenot/youtube-automation-prepare)** ⬅ *this repo* | Drive YouTube Studio → upload with metadata, channel switch, visibility |

**Flow:** `article → gaia → video-maker → youtube-automation-metadata → youtube-automation-prepare → YouTube`
(the published video is then embedded back into the blog article).

> ⚠️ **ACCOUNT SAFETY — READ THIS**
> The Camoufox profile (`.camoufox_profile/`) holds **live Google session
> cookies**. Anyone who gets it **controls your YouTube/Google account**. It is
> git-ignored, and `.githooks/pre-commit` blocks it once you run
> `git config core.hooksPath .githooks` (git does not enable a tracked hook
> on its own; see Setup) — **never** commit it, the
> fingerprint (`.camoufox_fp.pkl`), `debug/` screenshots (they show your logged-in
> account), or any `*.sqlite` / `cookies*.json`. This repo is public; keep the
> session private.

## Disclaimer

For personal/educational use. Automating YouTube may violate its Terms of
Service and can get an account rate-limited or suspended. Use your own account,
one session at a time, at your own risk. Provided AS IS.

## Setup

Use Python **3.11–3.13**. Camoufox **0.5.7** and Playwright **1.60.0** are
pinned together. The browser must match Camoufox's paired **156.0.1-beta.34**
release; a different build is rejected before launch.

```bash
python3.11 -m venv venv && venv/bin/pip install -r requirements.txt
git config core.hooksPath .githooks      # one-time per clone: enables the secret-audit pre-commit hook
venv/bin/python -m camoufox fetch      # one-time: download the Camoufox browser

# One-time: sign into the TARGET YouTube account (persists in .camoufox_profile/)
venv/bin/python login.py
```

`ffmpeg` (for `ffprobe`) must be on `PATH` for the length pre-check.

### Reuse an authorized Firefox session

Firefox is only the session source. Import into a new private Camoufox profile
and verify the expected authenticated Studio channel before saving it:

```bash
venv/bin/python login.py \
  --firefox-profile '/path/to/Firefox/Profiles/your.default-release' \
  --channel-handle @your-channel
venv/bin/python login.py --status --channel-handle @your-channel

# If the saved session later expires, refresh it from the same Firefox account.
venv/bin/python login.py \
  --firefox-profile '/path/to/Firefox/Profiles/your.default-release' \
  --channel-handle @your-channel --refresh
venv/bin/python login.py --status --channel-handle @your-channel
```

The importer takes a read-only online SQLite snapshot in memory. It imports
only cookies scoped to `youtube.com`, `www.youtube.com`, `studio.youtube.com`,
`google.com` and `accounts.google.com`, retains host/path scope and skips
expired, container and partitioned cookies. It never exports or logs cookie
values. An existing Camoufox profile is rejected; a failed identity check
discards the new temporary profile. `--refresh` requires an existing verified
profile bound to the same channel. It updates only the Google/YouTube session
cookies and restores the prior cookie files if authentication or channel
verification fails. If rollback itself fails, the private recovery directory is
retained and its path is reported. The channel binding, browser fingerprint and publication
journal remain in place. Subsequent commands use the bound private Camoufox
session. A lock prevents simultaneous use of the same profile. `--status` requires
an authenticated Studio channel page and visible account control; a saved SID
cookie alone does not count as a valid login.

For a separately installed paired browser, set `CAMOUFOX_EXECUTABLE_PATH` to
the Camoufox executable. Its release `version.json` must be in a parent
directory. On macOS, `application.ini` must be available beside the executable
(the browser archive provides it in `../Resources/application.ini`).

## Usage

```bash
# Check a public video_maker publication without uploading or pressing Publish
venv/bin/python publish.py \
    --video    ../video_maker/output/SLUG/SLUG.mp4 \
    --metadata ../video_maker/output/SLUG/SLUG_metadata.json \
    --thumbnail ../video_maker/output/SLUG/SLUG_thumbnail.png \
    --channel-handle @your-channel \
    --visibility public --require-public \
    --request-id your-unique-video-id --preflight --debug

# Publish after preflight; keep the same --request-id on every retry
venv/bin/python publish.py \
    --video clip.mp4 --metadata clip_metadata.json \
    --channel-handle @your-channel \
    --visibility public --require-public --request-id your-unique-video-id

# Manual, unlisted, on a channel by id
venv/bin/python publish.py --video clip.mp4 --title "Hi" \
    --channel-id UCxxxxxxxx --visibility unlisted
```

### Flags

`--video` (required), `--metadata` (video_maker JSON), `--thumbnail`,
`--title`/`--description`/`--tags` (overrides), `--channel-id` /
`--channel-handle`, `--visibility {private,unlisted,public}` (default
**private**), `--made-for-kids` (default: not for kids), `--allow-long`
(bypass the 15-min unverified block), `--verify-wait`, `--keep-open`, `--debug`.

`--require-public` rejects any visibility other than explicit `--visibility
public`; ordinary invocations retain the private default. `--preflight` checks
media, session, channel and existing uploads without attaching the file. If it
finds an existing title, it verifies that video's saved metadata and requested
visibility. A real publication rechecks the bound channel before attaching the
file and the channel plus selected visibility immediately before Save, then
reads the exact video's saved title, description and visibility.

Use `--request-id` for repeatable automation. The private SQLite journal in
`.local/publications.sqlite` records an uncertain attempt before opening the
upload. The same ID cannot upload again after a crash or failed wizard. Changed
media, metadata or publication options with the same ID are rejected. A verified
publication returns its saved result on a retry. If an attempt is uncertain,
find and finish its existing draft/video; retain the journal and do not assign
a new request ID to blindly retry. Title lookup also blocks existing uploads
and stops when Studio cannot be inspected. `--allow-duplicate` does not override
the durable request guard.

### Marketmaker identity checks

When Studio asks for identity verification or shows a CAPTCHA, hand the task
to the owner in a visible window on the dedicated Camoufox profile. Keep the
window open while the owner is working. When the check appears in a background
session, wait for the active Studio operation to release the profile before
opening the visible session. Preserve the original request and any attached
draft. Reconcile the existing transfer before attempting another attachment.

Tell the owner which channel needs attention after the actual challenge
appears. A Studio access-denied page requires selecting the correct channel
before the identity check can be confirmed.

### Schedule an uploaded video

Scheduling uses the video's Studio edit page, so the exact video id is the
source of truth and content-list hover tooltips cannot intercept a click:

```bash
venv/bin/python schedule_video.py \
  --channel-handle @your-channel \
  --video-id VIDEO_ID \
  --date 2026-08-03 \
  --time '5:00 PM' \
  --expect-timezone 'Pacific|GMT-7|PDT|PT'
```

Add `--dry-run --debug` to fill and screenshot the schedule without saving it.
The command verifies the active channel, timezone, accepted date/time and the
values stored by Studio after saving. Re-running the same schedule is a no-op.

#### A series of videos and Shorts

`schedule_list.py` schedules a whole plan in one browser session. The plan holds one
time zone (as Studio's zone list names the city) and the videos in any order;
`kind` is the tab that holds the video, `video` or `short`:

```json
{"timezone": "New York",
 "videos": [{"id": "VIDEO_ID", "kind": "short", "date": "2026-12-28", "time": "4:00 PM"}]}
```

```bash
python schedule_list.py @handle CHANNEL_ID plan.json --dry-run --only VIDEO_ID
python schedule_list.py @handle CHANNEL_ID plan.json
```

Every video must be Private before the run. After saving, the row is read again and
must say Scheduled; its text goes into the plan as `studio`. Studio shows that date in
the time zone of this computer, so it can differ from the plan by a day. The run stops
at the first failure. Start it again: videos that are already scheduled are skipped.

### Playlists and courses

`playlist.py` puts videos into a plain playlist in watching order. `course.py`
makes a YouTube course (Studio: Create > New course) from videos that are already
on the channel, and keeps its order:

```bash
# create: title, description, language and videos from a spec (--dry-run stops before Create)
python course.py @handle --spec course.json
# existing course: Manual order, every video moved into the spec order, order read back
python course.py @handle --fix-order PLxxxx --order Manual --spec course.json
# existing course: retype title and description from the spec
python course.py @handle --update PLxxxx --spec course.json
```

To add a new video to a course that exists, use `playlist.py` with `--existing-only`:
a wrong title is then an error and never makes a second playlist.

```bash
python playlist.py @handle --existing-only --title "Exact course title" --ids=VIDEO_ID
```

The spec is JSON: `title`, `description`, `language` (as Studio names it,
for example `English`) and `videos`, a list of `{"id", "title"}` in watching order.
`visibility` is optional (`Public`, `Unlisted` or `Private`): without it Studio
makes the course public.

- Videos are picked in the Add videos dialog by the id in their thumbnail URL.
- The dialog does not keep the click order, and a new course defaults to
  "Date published (newest)". So `course.py` sets Manual order and, on the
  public playlist page, sends each video to the bottom in spec order, then
  reads the order back and fails if it differs.
- youtube.com edits a playlist only in the viewer's interface language. A course
  in another language is switched to English for the reorder and back right
  after, also when the reorder fails.
- It does not create a second course with a title that already exists.

### Exit codes

`0` ok · `2` bad args · `3` not logged in · `4` couldn't start upload ·
`5` details failed · `6` couldn't finish/verify · `7` blocked by "Verify it's
you" (clear it once in the window with `--keep-open`) · `8` pre-check failed
(video too long for an unverified channel — verify the channel or `--allow-long`).
`9` failed/uncertain publication or unsafe preflight · `10` existing title ·
`11` previously started request whose publication is uncertain.

## Why videos get rejected as "Processing abandoned"

Unverified channels can't upload videos longer than **15 minutes**. The
pre-check blocks these before wasting an upload. Verify the channel at
youtube.com/verify, or pass `--allow-long` if the channel is already verified.
