import pytest

from set_thumbnail import picture_taken


@pytest.mark.parametrize("state, taken", [
    ({"text": "Uploading…", "pictures": 1, "can_save": True}, False),
    ({"text": "", "pictures": 0, "can_save": True}, False),
    ({"text": "", "pictures": 1, "can_save": False}, False),
    ({"text": "", "pictures": 1, "can_save": True}, True),
])
def test_save_waits_until_the_picture_is_taken(state, taken):
    assert picture_taken(state) is taken
