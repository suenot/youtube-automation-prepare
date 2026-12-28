import delete_video as dv


class Keyboard:
    async def press(self, key):
        pass


class Entry:
    def __init__(self, page, text):
        self.page, self.text = page, text

    async def is_visible(self):
        return True

    async def inner_text(self):
        return self.text

    async def click(self, **_):
        self.page.clicked.append(self.text)


class Locator:
    def __init__(self, items):
        self.items = items

    async def count(self):
        return len(self.items)

    def nth(self, i):
        return self.items[i]

    @property
    def first(self):
        return self.items[0]


class Button:
    async def evaluate(self, _):
        pass


class Page:
    """A Studio page whose menu, title or error text shows up after some waits."""

    def __init__(self, entries=(), after=0, title_after=None, text="", text_after=0):
        self.entries, self.after = entries, after
        self.title_after, self.text, self.text_after = title_after, text, text_after
        self.waits, self.clicked, self.keyboard = 0, [], Keyboard()

    async def wait_for_timeout(self, _):
        self.waits += 1

    def locator(self, selector):
        if selector == dv.TITLE:
            there = self.title_after is not None and self.waits >= self.title_after
            return Locator([object()] if there else [])
        return Locator([Entry(self, t) for t in self.entries]
                       if self.waits >= self.after else [])

    async def evaluate(self, _):
        return self.text if self.waits >= self.text_after else ""


MENU = Locator([Button()])


async def test_a_late_menu_entry_is_pressed():
    page = Page(["Download", "Delete", "Promote"], after=7)
    assert await dv.click_delete_entry(page, MENU, 5)
    assert page.clicked == ["Delete"]


async def test_only_the_exact_entry_counts():
    page = Page(["Download", "Delete captions"])
    assert not await dv.click_delete_entry(page, MENU, 0.2)
    assert page.clicked == []


async def test_error_page_means_deleted():
    assert await dv.after_delete(Page(text=dv.GONE_TEXT + ".", text_after=5), 5) is True


async def test_title_means_still_there():
    assert await dv.after_delete(Page(title_after=5), 5) is False


async def test_a_page_that_never_loads_is_not_reported_as_deleted():
    assert await dv.after_delete(Page(), 0.2) is None
