from src.validation.article import validate_article

GOOD = " ".join(f"word{i}" for i in range(300))


def test_good_article_passes():
    assert validate_article({"url": "https://a.com/x", "title": "A real title", "content": GOOD}, 150, 5)[0] == "success"


def test_short_body_is_incomplete():
    status, notes = validate_article({"url": "https://a.com/x", "title": "A real title", "content": "too short"}, 150, 5)
    assert status == "incomplete" and "too short" in notes


def test_missing_title_is_incomplete():
    assert validate_article({"url": "https://a.com/x", "title": None, "content": GOOD}, 150, 5)[0] == "incomplete"


def test_error_page_is_incomplete():
    body = "Please enable javascript and verify you are human. " * 20
    assert validate_article({"url": "https://a.com/x", "title": "Just a moment...", "content": body}, 150, 5)[0] == "incomplete"


def test_bad_url_is_incomplete():
    assert validate_article({"url": "notaurl", "title": "A real title", "content": GOOD}, 150, 5)[0] == "incomplete"