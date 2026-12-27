import json

import pytest

import schedule_list


ITEM = {"id": "abc", "kind": "short", "date": "2026-12-28", "time": "4:00 PM"}


def plan_file(tmp_path, videos, **more):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps({"timezone": "New York", "videos": videos, **more}))
    return str(path)


def test_a_good_plan_is_read(tmp_path):
    assert schedule_list.load_plan(plan_file(tmp_path, [ITEM]))["videos"] == [ITEM]


@pytest.mark.parametrize("videos, more, words", [
    ([ITEM], {"timezone": ""}, "timezone"),
    ([{**ITEM, "kind": "live"}], {}, "kind"),
    ([ITEM, ITEM], {}, "twice"),
    ([{**ITEM, "date": "28.12.2026"}], {}, None),
])
def test_a_plan_that_studio_cannot_carry_out_is_refused(tmp_path, videos, more, words):
    with pytest.raises(ValueError, match=words):
        schedule_list.load_plan(plan_file(tmp_path, videos, **more))


class Studio:
    """The state of one row and the actions the tool took."""

    def __init__(self, monkeypatch, before, after="Scheduled"):
        self.states = [before, after]
        self.done = []

        async def open_tab(page, channel_id, kind):
            self.done.append(f"tab {kind}")

        async def find_row(page, vid):
            return {"state": self.states.pop(0)}

        async def press(page, label):
            self.done.append(label)

        async def values(page):
            return ("Dec 28, 2026", "4:00 PM")

        async def nothing(*args, **kwargs):
            return None

        monkeypatch.setattr(schedule_list, "open_tab", open_tab)
        monkeypatch.setattr(schedule_list, "open_dialog", nothing)
        monkeypatch.setattr(schedule_list, "shot", nothing)
        monkeypatch.setattr(schedule_list.rp, "find_row", find_row)
        monkeypatch.setattr(schedule_list.rp, "set_zone", nothing)
        monkeypatch.setattr(schedule_list.rp, "press", press)
        monkeypatch.setattr(schedule_list.sv, "open_schedule", nothing)
        monkeypatch.setattr(schedule_list.sv, "choose_date", nothing)
        monkeypatch.setattr(schedule_list.sv, "fill_time", nothing)
        monkeypatch.setattr(schedule_list.sv, "schedule_values", values)


class Page:
    class keyboard:
        @staticmethod
        async def press(key):
            return None

    async def wait_for_timeout(self, ms):
        return None

    async def evaluate(self, script, vid):
        return "title | Scheduled | Dec 28, 2026"

    def get_by_role(self, *args, **kwargs):
        class Nobody:
            async def count(self):
                return 0
        return Nobody()


@pytest.mark.asyncio
async def test_a_private_short_is_scheduled_and_read_again(monkeypatch):
    studio, item = Studio(monkeypatch, "Private"), dict(ITEM)
    await schedule_list.schedule(Page(), "UC", item, "New York", dry_run=False)
    assert studio.done == ["tab short", "Schedule", "tab short"]
    assert item["studio"] == "title | Scheduled | Dec 28, 2026"


@pytest.mark.asyncio
async def test_a_scheduled_video_is_left_alone(monkeypatch):
    studio, item = Studio(monkeypatch, "Scheduled"), dict(ITEM)
    await schedule_list.schedule(Page(), "UC", item, "New York", dry_run=False)
    assert studio.done == ["tab short"]
    assert "studio" in item


@pytest.mark.asyncio
async def test_a_public_video_is_an_error(monkeypatch):
    studio = Studio(monkeypatch, "Public")
    with pytest.raises(RuntimeError, match="expected Private"):
        await schedule_list.schedule(Page(), "UC", dict(ITEM), "New York", dry_run=False)
    assert "Schedule" not in studio.done


@pytest.mark.asyncio
async def test_a_row_that_stays_private_after_saving_is_an_error(monkeypatch):
    Studio(monkeypatch, "Private", after="Private")
    with pytest.raises(RuntimeError, match="not Scheduled"):
        await schedule_list.schedule(Page(), "UC", dict(ITEM), "New York", dry_run=False)


@pytest.mark.asyncio
async def test_a_dry_run_saves_nothing(monkeypatch):
    studio, item = Studio(monkeypatch, "Private"), dict(ITEM)
    await schedule_list.schedule(Page(), "UC", item, "New York", dry_run=True)
    assert studio.done == ["tab short"]
    assert "studio" not in item
