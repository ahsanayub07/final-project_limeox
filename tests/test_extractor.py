from src.extractors.article import extract_article

PARAS = "".join(
    f"<p>Paragraph {i}: the city council met on Tuesday evening to discuss budget item number {i}, "
    f"and members debated funding for roads, schools, parks and public transport at considerable length "
    f"before voting on proposal {i * 7} after hearing from residents.</p>\n"
    for i in range(1, 13)
)
HTML = f"""<html><head><title>Council approves budget - Example News</title>
<meta name="author" content="Jane Doe">
<link rel="canonical" href="/news/council-budget">
<meta property="article:published_time" content="2026-11-25T10:00:00Z"></head>
<body><nav>Home | World | Sport</nav><article><h1>Council approves budget</h1>{PARAS}</article>
<footer>Copyright Example News</footer></body></html>"""


def test_extracts_body_and_metadata():
    r = extract_article(HTML, "https://example.com/news/council-budget?utm_source=x")
    assert r["content"] and r["word_count"] > 200
    assert "Council approves" in (r["title"] or "")
    assert "Jane Doe" in (r["author"] or "")
    assert r["canonical_url"] == "https://example.com/news/council-budget"
    assert r["published_meta"].year == 2026
    assert "Home | World" not in r["content"]


def test_empty_page_gives_none_not_invented_values():
    r = extract_article("<html><body></body></html>", "https://example.com/x")
    assert r["content"] is None and r["author"] is None and r["published_meta"] is None