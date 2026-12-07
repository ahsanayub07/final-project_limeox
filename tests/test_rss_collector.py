import feedparser

from src.rss.collector import entry_to_dict

SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Test</title>
<item><title>Headline one</title><link>https://example.com/a?x=1</link>
<pubDate>Wed, 25 Nov 2026 10:00:00 GMT</pubDate>
<description>Summary text</description>
<source url="https://publisher.example">Example News</source></item>
<item><title>No date item</title><link>https://example.com/b</link></item>
</channel></rss>"""


def test_entry_with_all_fields():
    e = entry_to_dict(feedparser.parse(SAMPLE).entries[0], {"source": None})
    assert e["link"] == "https://example.com/a?x=1"
    assert e["source_name"] == "Example News"
    assert e["source_url"] == "https://publisher.example"
    assert e["published_at"].year == 2026
    assert e["description"] == "Summary text"


def test_missing_values_stay_none():
    e = entry_to_dict(feedparser.parse(SAMPLE).entries[1], {"source": "Fallback Paper"})
    assert e["published_at"] is None      # never invented
    assert e["description"] is None
    assert e["source_name"] == "Fallback Paper"