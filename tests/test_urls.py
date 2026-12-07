from src.common.urls import domain_of, normalize_url, url_fingerprint


def test_tracking_removed_and_host_cleaned():
    assert normalize_url("https://WWW.Example.com:443/a/b?utm_source=x&id=7#top") == "https://www.example.com/a/b?id=7"


def test_bbc_rss_parameters_removed():
    assert normalize_url("https://www.bbc.com/news/x?at_medium=RSS&at_campaign=rss") == "https://www.bbc.com/news/x"


def test_different_articles_stay_different():
    a = url_fingerprint(normalize_url("https://example.com/story?id=1"))
    b = url_fingerprint(normalize_url("https://example.com/story?id=2"))
    assert a != b


def test_invalid_urls():
    assert normalize_url("ftp://example.com/x") is None
    assert normalize_url("") is None
    assert normalize_url(None) is None


def test_domain():
    assert domain_of("https://www.Example.com/a") == "example.com"