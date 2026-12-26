"""The language list of Studio may fill some seconds after the dropdown opens."""
import pytest

import course


class Item:
    def __init__(self, page, text):
        self.page, self.text = page, text

    async def inner_text(self):
        return f"\n  {self.text} "

    async def scroll_into_view_if_needed(self):
        pass

    async def click(self):
        self.page.clicked.append(self.text)


class Options:
    def __init__(self, page, wanted):
        self.page, self.wanted = page, wanted

    def shown(self):
        late = self.page.waited >= self.page.ready_ms
        return [t for t in self.page.languages if late and self.wanted in t]

    async def count(self):
        return len(self.shown())

    def nth(self, i):
        return Item(self.page, self.shown()[i])


class Page:
    def __init__(self, languages, ready_ms):
        self.languages, self.ready_ms, self.waited, self.clicked = languages, ready_ms, 0, []

    def locator(self, selector):
        page = self

        class All:
            def filter(self, has_text):
                return Options(page, has_text)
        return All()

    async def wait_for_timeout(self, ms):
        self.waited += ms


@pytest.mark.asyncio
@pytest.mark.parametrize("ready_ms", [0, 6000])
async def test_the_exact_language_is_found_also_when_the_list_is_late(ready_ms):
    page = Page(["Belarusian", "Russian (Latin)", "Russian"], ready_ms)
    await course.pick_language(page, "Russian")
    assert page.clicked == ["Russian"]


@pytest.mark.asyncio
async def test_a_language_that_never_comes_is_an_error():
    page = Page(["Belarusian"], 0)
    with pytest.raises(RuntimeError, match="not in the list"):
        await course.pick_language(page, "Russian")
    assert page.clicked == [] and page.waited == 20000
