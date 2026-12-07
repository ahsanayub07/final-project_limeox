# Final scraping report

- created_at: 2026-12-01T18:57:34
- target: 50000
- counted_successful_articles: 62223
- target_reached: True
- shortfall: 0
- rss_feeds_checked: 41
- rss_feeds_returning_entries: 29
- rss_entries_collected: 240280
- unique_urls_discovered: 240280
- scraping_attempts_total: 85964
- batches_run: 228
- successful_articles_all: 63288
- incomplete_articles: 19814
- failed_urls: 1298
- retryable_urls_waiting: 250
- pending_urls: 136870
- excluded_urls: 19002
- exact_duplicates: 1065
- near_duplicates: 2051
- duplicate_groups_rows: 3116
- average_word_count: 576.66
- average_scraping_seconds: 3.36
- total_batch_hours: 57.73
- counted_articles_per_batch_hour: 1077.78

## source_distribution_top30

- The Express Tribune: 8643
- ScienceDaily: 8139
- (unknown): 8005
- CNBC: 7750
- TechCrunch: 7011
- CBS News: 6234
- Gardening Australia: 5774
- The Verge: 5561
- France 24: 3319
- The Guardian: 400
- the Guardian: 328
- Dawn: 316
- Behind The News: 272
- BBC News: 259
- ABC News (Australia): 105
- ABC International Development: 29
- ABC listen: 25
- Deutsche Welle: 15
- ABC Asia: 11
- Images: 2
- ABC Brisbane: 2
- ABC iview: 1
- © Kenzo Tribouillard, AFP: 1
- © Rocio Ruz, Europa Press via AP: 1
- © Ronen Zvulun, Reuters: 1
- © Jewel Samad, Maya Levin via AFP: 1
- © Abdul Saboor, Reuters: 1
- © Dado Ruvic, Reuters: 1
- © Manu Fernandez, AP: 1
- © Charles Sykes, AP Photo: 1

## domain_distribution_top30

- tribune.com.pk: 8709
- sciencedaily.com: 8139
- bbc.com: 7934
- cnbc.com: 7750
- techcrunch.com: 7011
- cbsnews.com: 6234
- abc.net.au: 6220
- theverge.com: 5561
- france24.com: 3340
- theguardian.com: 728
- dawn.com: 322
- bbc.co.uk: 259
- dw.com: 15
- epaper.dawn.com: 1

## http_error_counts

- network/other: 1587
- 404: 1066
- 403: 126
- 405: 21
- 500: 3
- 410: 3
- 401: 1
- 406: 1

## extraction_methods

- trafilatura: 73700
- bs4_paragraphs: 9401
- none: 1

## paused_domains

- npr.org: 3 connection errors in a row
- news.sky.com: 4 blocked responses (HTTP 403)

## database_structure

- rss_feeds: {'rows': 41, 'columns': ['feed_id (bigint)', 'feed_url (text)', 'feed_name (text)', 'feed_type (text)', 'is_active (boolean)', 'last_checked_at (timestamp with time zone)', 'last_http_status (smallint)', 'last_entry_count (integer)', 'last_error (text)']}
- rss_entries: {'rows': 240280, 'columns': ['entry_id (bigint)', 'feed_id (bigint)', 'feed_url (text)', 'entry_link (text)', 'title (text)', 'source_name (text)', 'source_url (text)', 'published_at (timestamp with time zone)', 'description (text)', 'discovered_at (timestamp with time zone)', 'url_hash (character)', 'queue_status (text)', 'domain (text)', 'batch_id (bigint)', 'attempt_count (smallint)', 'next_retry_at (timestamp with time zone)', 'last_error (text)', 'last_http_status (smallint)', 'locked_at (timestamp with time zone)', 'updated_at (timestamp with time zone)']}
- articles: {'rows': 83102, 'columns': ['article_id (bigint)', 'entry_id (bigint)', 'title (text)', 'content (text)', 'author (text)', 'description (text)', 'source_name (text)', 'domain (text)', 'original_url (text)', 'canonical_url (text)', 'published_at (timestamp with time zone)', 'scraped_at (timestamp with time zone)', 'word_count (integer)', 'extraction_status (text)', 'extraction_method (text)', 'http_status (smallint)', 'url_hash (character)', 'content_hash (character)', 'simhash (bigint)', 'sh_b0 (integer)', 'sh_b1 (integer)', 'sh_b2 (integer)', 'sh_b3 (integer)', 'rss_feed_url (text)', 'rss_discovered_at (timestamp with time zone)', 'attempt_count (smallint)', 'error_message (text)', 'duplicate_status (text)', 'duplicate_of (bigint)', 'similarity (real)', 'fetch_seconds (real)', 'validation_notes (text)', 'batch_id (bigint)']}
- scraping_batches: {'rows': 228, 'columns': ['batch_id (bigint)', 'status (text)', 'batch_size (integer)', 'entries_claimed (integer)', 'new_urls_since_last_batch (integer)', 'settings (jsonb)', 'started_at (timestamp with time zone)', 'ended_at (timestamp with time zone)', 'note (text)']}
- failed_articles: {'rows': 2808, 'columns': ['failure_id (bigint)', 'entry_id (bigint)', 'url (text)', 'domain (text)', 'http_status (smallint)', 'error_message (text)', 'attempt_no (smallint)', 'resulting_status (text)', 'batch_id (bigint)', 'failed_at (timestamp with time zone)']}
- duplicate_groups: {'rows': 3116, 'columns': ['group_id (bigint)', 'kind (text)', 'original_article_id (bigint)', 'duplicate_article_id (bigint)', 'similarity (real)', 'created_at (timestamp with time zone)']}
- scraping_logs: {'rows': 451, 'columns': ['log_id (bigint)', 'logged_at (timestamp with time zone)', 'level (text)', 'event (text)', 'detail (text)']}
- domain_pauses: {'rows': 2, 'columns': ['domain (text)', 'paused_until (timestamp with time zone)', 'reason (text)', 'blocked_count (integer)']}

## known_limitations

- Article supply depends on how many new items the permitted RSS feeds publish.
- Google News feeds are excluded (robots.txt disallows them).
- JavaScript-only pages are not rendered; no browser fallback is enabled.
- Paywalled or blocked pages are recorded as incomplete/failed and not bypassed.
- Publication time may be date-only when the page gives only a date; missing values stay NULL.
- Near-duplicate detection uses SimHash with threshold <= 3 bits (index is exact up to 3).
- Scraping time = download latency + extraction time per article.
