# Changelog

All notable changes to this project are documented in this file.

The format is based on Keep a Changelog, and this project follows Semantic
Versioning.

## [Unreleased]

## [0.6.0] - 2026-12-30

### Added

- `retitle.py`: drops "(Day N)" and "(Lesson N)" from all titles of a channel in one Studio session. A first run lists the videos and writes a plan, `--apply` renames what the plan says.

## [0.5.2] - 2026-12-28

### Fixed

- `delete_video.py` waits up to 45 seconds for the "Delete" entry of the Options menu instead of one look after 1.5 seconds. On a slow page it stopped with "no 'Delete' entry" and the video stayed (#20).
- `delete_video.py` reports `DELETED` only when Studio shows its error page for the video. A page that was slow to load used to give the same answer. An unclear result is now "NOT CONFIRMED" with exit code 1 (#20).
- `VERSION` follows the changelog again (it still said 0.4.4 in 0.5.1).

## [0.5.1] - 2026-12-27

### Fixed

- `set_thumbnail.py` and `edit_details.py` open a video whose row stands below the visible part of the Content list. Scheduled videos stand first there, so a video uploaded today was reported as opened while the list was still on the screen (#18).

## [0.5.0] - 2026-12-27

### Added

- `schedule_list.py` schedules a list of videos and Shorts in one Studio session. Each video has its own date, and the list is read back from Studio after every save. Before, a series needed one command and one browser start per video, and Shorts could not be scheduled from the content list.

## [0.4.5] - 2026-12-27

### Fixed

- `course.py` waits up to 20 seconds for the language list of Studio instead of a fixed 1.5 seconds. On a slow page the run stopped with "language not in the list" after `--fix-order`, and a non-English course stayed marked as English. The switch back is now tried twice.

## [0.4.4] - 2026-12-26

### Added

- `playlist.py --existing-only` adds videos to a course or playlist that already exists. A title that is not in the list is an error, so a typo no longer creates a second playlist.

### Changed

- `playlist.py` runs without a window, like the other tools. `--headed` shows it.

### Fixed

- `playlist.py` ends with an error code when a video could not be added. It used to report success.

## [0.4.3] - 2026-12-26

### Added

- `course.py` takes `visibility` from the spec. Studio makes a new course public by default, also when its videos are still private.

### Fixed

- `finish_draft.py` opens the draft by the page of its own video. The list has the same "Edit draft" button on every row and keeps Shorts on another tab, so it could open another draft or none.
- `finish_draft.py` ends after Save. It waited up to an hour for the transfer of a file that YouTube already had.
- `set_thumbnail.py` presses Save after Studio has taken the picture and waits for "Changes saved". It used to save the page too early, and the cover was lost.
- `course.py` reads the order of a course made of Shorts, which youtube.com shows as a grid of covers.
- Tools that open an existing video go to its page when the row is not on the first page of Content.
- `VERSION` follows the changelog again (it still said 0.4.1 in 0.4.2).

## [0.4.2] - 2026-12-25

### Fixed

- Tools that open an existing video in Studio also find Shorts: Studio lists them on their own tab of Content.
- `set_thumbnail.py` checks the cover of a Short by its 9:16 middle, because YouTube also returns it inside a 16:9 frame, and it never puts the picture into another file field of the page.

## [0.4.1] - 2026-12-24

### Fixed

- The browser makes no sound: a player on a YouTube or Studio page is no longer heard on the machine that runs the job.

## [0.4.0] - 2026-12-21

### Added

- `course.py` creates a YouTube course from existing videos in watching order, and fixes the order or the texts of an existing one (`--fix-order`, `--update`). It sets Manual order and moves the videos into the spec order itself, because the Add videos dialog does not keep the click order and a new course starts as "Date published (newest)". It reads the order back from the playlist page and exits 1 when it differs. A course in a language other than the account's interface language is switched to English for the reorder and back, since youtube.com only edits a playlist in the viewer's language. Reason: a 16-lesson course had to be watched in order, and both first attempts showed the last lesson first.

## [0.3.0] - 2026-12-12

### Changed

- Document the visible Camoufox handoff for Marketmaker identity checks and CAPTCHAs.

### Fixed

- `set_thumbnail.py` proves the thumbnail instead of trusting the Save click. After saving it reloads Studio, downloads every thumbnail image Studio shows for the video, compares it with the PNG (32x18 grey, mean difference, pass at 0.08 or less; measured 0.001-0.002 for our covers, 0.11 for another lesson's cover) and exits 1 when none matches. A verified pair writes `<png stem>.uploaded.json` (video id, handle, sha256 of the PNG), which the lesson flow gate reads. `--check` verifies without changing anything. Reason: two lesson 3 drafts kept YouTube's auto frame while the notes said the covers were set.
- `publish.py` also looks for `ytcp-thumbnail-uploader input[type='file']` (the selector `set_thumbnail.py` uses), waits up to 30 s for it, and logs `WARNING: THUMBNAIL NOT SET` instead of a quiet "skipping".
- Click Studio's controls with the mouse instead of dispatching `MouseEvent` sequences at the elements found in the shadow DOM. A dispatched event reaches the handler carrying `isTrusted: false`, which is a page's plainest sign that nobody clicked anything. The shadow-DOM search stays; it only reads. Affects `finish_draft_from_list.py`, `set_video_language.py` and `upload_subtitles.py`.
- Type the upload title and description instead of trying `insert_text`, then `fill`, then `type(delay=0)`, then `execCommand("insertText")`. Measured on a probe page, all four put the text in with a single `input` event and not one keystroke. Typing produces the per-character input events Polymer listens for, so the persisted model is updated the same way; the existing read-back verification is unchanged, so a field that does not take the text still fails.
- Scroll the virtualized language dropdown with the wheel rather than by assigning `scrollTop` from page script.

### Added

- `human.py`, the input module measured and documented in `docs-site/@docs/guides/what-a-page-sees-when-we-type.md`, kept in step with the copy in `tiktok-automation`: an eased approach to a control, a pause before pressing, typing with a varying interval, insertion for what a keyboard cannot produce, and a real clipboard paste, which is the default for long, multi-line or non-ASCII text (`allow_clipboard=False` turns it off).
- `youtube_ui.click_text_in_shadow` and `youtube_ui.wheel_scroll_list`.
- Test that fails the build if any module in the repository fabricates a browser event or calls `execCommand` again, and a test that the upload field is typed into rather than filled.

### Changed

- Pin the Camoufox browser to build 158.0 beta.40, kept in the project (`.camoufox-browser/`, git-ignored) instead of the package's paired 156.0.1-beta.34 and the user cache. `camoufox_session.verify_browser_build` refuses any other build, and passes `ff_version` because the library cannot read the version of a build outside its cache.
- Always open Camoufox as a wide landscape window (1700x1060, viewport 1700x948). The fingerprint's `window` block and the profile's `xulstore.json` are rewritten on every launch, so a stored small or square window can no longer come back.
- Rename the repository to `youtube-automation-prepare` and update the README
  project name and pipeline links.

## [0.2.2] - 2026-11-23

### Fixed

- Keep the Studio transfer open while its upload percentage advances. A stalled transfer still times out and keeps its file available for recovery.

## [0.2.1] - 2026-10-08

### Added

- Refresh a saved, channel-bound Camoufox session from a read-only Firefox
  cookie snapshot with `login.py --refresh`. Keep the profile fingerprint,
  channel binding and publication journal; restore the previous cookie files
  if authentication or channel verification fails. Retain the private recovery
  copy if rollback itself fails.

### Fixed

- Treat a Google sign-in or account-chooser redirect as signed out even when
  stale SID cookies remain. Require an authenticated Studio channel or video page and
  visible account control before continuing.

## [0.2.0] - 2026-10-07

### Added

- Import a scoped, read-only Firefox cookie snapshot into Camoufox only after
  verifying the expected authenticated YouTube channel.
- Verify the saved session with `login.py --status`, run publication preflight
  without uploading, and require Public explicitly with `--require-public`.
- Persist started requests before upload with `--request-id` to prevent a
  second upload after a crash, uncertain result or verified publication.

### Fixed

- Stop on unresolved/mismatched channels, unreadable duplicate lists and upload
  inspection failures; recheck channel and visibility before submitting.
- Require the exact saved video's title, description and visibility to match
  before reporting publication success.
- Pin Camoufox 0.5.7 and Playwright 1.60.0 to the paired browser release, retain a
  stable fingerprint and prevent concurrent use of the persistent profile.

## [0.1.10] - 2026-08-16

### Fixed

- Refuse `Next` and `Save` while any visible input, textarea, select, or
  contenteditable in the active upload wizard is invalid or visually red.
- Persist Studio descriptions through the Polymer input event path and verify
  exact title and description values before advancing.

## [0.1.9] - 2026-08-16

### Fixed

- Fill the visible title and description fields in the draft wizard instead of
  hidden duplicates from the editor behind it.

## [0.1.8] - 2026-08-16

### Fixed

- Wait for Studio's draft banner and open its shadow-DOM action before editing
  a stranded upload.

## [0.1.7] - 2026-08-15

### Fixed

- Detect invalid or visually red inputs, textareas, and selectors before the
  upload flow presses `Next`, and stop with field-level diagnostics.
- Focus and verify upload title and description fields before advancing.
- Verify title and description after upload, and support the current Studio Save control.

- Activate Studio's visible "Select files" control when the upload modal has
  mounted without exposing its file input yet.

## [0.1.4] - 2026-08-11

### Fixed

- Verify that Public visibility is saved before closing Studio.

## [0.1.3] - 2026-08-11

### Fixed

- Wait for the Studio video editor to mount before changing visibility.
- Preserve Studio's selected timed-caption option before continuing.

## [0.1.2] - 2026-08-11

### Fixed

- Upload timed caption files through Studio's current `Upload manual` dialog.

## [0.1.1] - 2026-08-11

### Fixed

- Open the target channel's upload route directly instead of returning through
  the Studio dashboard.
- Stop after one bounded upload-dialog attempt when Studio does not mount a
  file input.

## [0.1.0] - 2026-08-11

### Fixed

- Wait for the active YouTube Studio channel before using channel controls.
- Wait for the upload launcher to become visible before starting an upload.
