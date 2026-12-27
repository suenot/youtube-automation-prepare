import pytest
from youtube_ui import all_text, first_visible, open_video_via_ui, verify_gate_present


class FakePage:
    def __init__(self, text):
        self._text = text

    async def evaluate(self, _js):
        return self._text


@pytest.mark.asyncio
async def test_all_text_returns_evaluate():
    assert await all_text(FakePage("hello")) == "hello"


@pytest.mark.asyncio
async def test_gate_detected_straight_apostrophe():
    assert await verify_gate_present(FakePage("please verify it's you now")) is True


@pytest.mark.asyncio
async def test_gate_detected_curly_apostrophe():
    assert await verify_gate_present(FakePage("verify it’s you")) is True


@pytest.mark.asyncio
async def test_gate_absent():
    assert await verify_gate_present(FakePage("channel dashboard")) is False


class Candidate:
    def __init__(self, visible):
        self.visible = visible

    async def is_visible(self):
        return self.visible


class Candidates:
    def __init__(self, items):
        self.items = items

    async def count(self):
        return len(self.items)

    def nth(self, index):
        return self.items[index]


class DuplicateFieldPage:
    def __init__(self):
        self.hidden = Candidate(False)
        self.visible = Candidate(True)
        self.waits = 0

    def locator(self, _selector):
        return Candidates([self.hidden, self.visible])

    async def wait_for_timeout(self, _timeout_ms):
        self.waits += 1


@pytest.mark.asyncio
async def test_first_visible_skips_hidden_field_behind_modal():
    page = DuplicateFieldPage()

    field = await first_visible(page, ["#title-textarea #textbox"], 1000)

    assert field is page.visible
    assert page.waits == 0


class ContentPage:
    """Studio's Content page: a video is found only on its own tab."""
    url = "https://studio.youtube.com/channel/x"

    def __init__(self, tabs, opens=False, dead=False):
        self.tabs, self.tab, self.found, self.mouse = tabs, "Videos", None, self
        self.opens, self.dead = opens, dead  # dead: a click on a row hits nothing

    async def wait_for_timeout(self, _ms):
        pass

    async def evaluate(self, _js, arg):
        text = arg.get("text")
        ok = text == "Content" or text in self.tabs or arg.get("href", "").removeprefix("/video/") in self.tabs[self.tab]
        self.found = arg
        return {"x": 50, "y": 50} if ok else None

    async def move(self, _x, _y):
        pass

    async def goto(self, url, **_kw):
        self.url = url if self.opens else "https://studio.youtube.com/channel/x"

    async def click(self, _x, _y):
        self.tab = self.found.get("text") if self.found.get("text") in self.tabs else self.tab
        if "href" in self.found and not self.dead:
            self.url = f"https://studio.youtube.com{self.found['href']}/edit"


@pytest.mark.asyncio
async def test_video_is_found_on_the_videos_tab():
    page = ContentPage({"Videos": ["aaa"], "Shorts": ["bbb"]})
    assert await open_video_via_ui(page, "aaa") is True
    assert page.tab == "Videos"


@pytest.mark.asyncio
async def test_short_is_found_on_the_shorts_tab():
    page = ContentPage({"Videos": ["aaa"], "Shorts": ["bbb"]})
    assert await open_video_via_ui(page, "bbb") is True
    assert page.tab == "Shorts"


@pytest.mark.asyncio
async def test_unknown_video_is_reported():
    page = ContentPage({"Videos": ["aaa"], "Shorts": ["bbb"]})
    assert await open_video_via_ui(page, "ccc") is False


@pytest.mark.asyncio
async def test_video_missing_from_the_list_is_opened_by_its_page():
    page = ContentPage({"Videos": ["aaa"], "Shorts": ["bbb"]}, opens=True)
    assert await open_video_via_ui(page, "ccc") is True


@pytest.mark.asyncio
async def test_click_that_opens_nothing_is_not_a_success():
    page = ContentPage({"Videos": ["aaa"], "Shorts": ["bbb"]}, dead=True)
    assert await open_video_via_ui(page, "bbb") is False


@pytest.mark.asyncio
async def test_click_that_opens_nothing_leads_to_the_page_of_the_video():
    page = ContentPage({"Videos": ["aaa"], "Shorts": ["bbb"]}, opens=True, dead=True)
    assert await open_video_via_ui(page, "bbb") is True
    assert "/video/bbb" in page.url
