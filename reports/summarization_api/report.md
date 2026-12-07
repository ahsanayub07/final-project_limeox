# Scraping and summarization report
Created: 2026-12-02T10:48:34. All numbers come from the database.

## Scraping
- Rows stored in `articles`: **83,102** (includes failed, incomplete and excluded rows).

| extraction_status | rows |
| --- | --- |
| success | 63,288 |
| incomplete | 19,814 |

| duplicate_status | rows |
| --- | --- |
| unique | 79,986 |
| near_duplicate | 2,051 |
| exact_duplicate | 1,065 |

## Cleaning (nothing was deleted; rows are only marked)
- Rows checked: **83,102**
- Usable: **62,210**
- Not usable: **20,892** (one row can have several reasons)

| flag | rows |
| --- | --- |
| flag_exact_duplicate | 1,065 |
| flag_future_date | 0 |
| flag_missing_author | 33,695 |
| flag_missing_content | 1 |
| flag_missing_date | 1 |
| flag_missing_title | 1 |
| flag_mostly_non_latin | 7 |
| flag_near_duplicate | 2,051 |
| flag_not_successful | 19,814 |
| flag_possible_live_blog | 57 |
| flag_possible_paywall | 0 |
| flag_too_short | 19,637 |

## Usable articles by publisher country (home country of the publisher, not the news topic)
| country | usable articles |
| --- | --- |
| USA | 34,695 |
| Pakistan | 9,023 |
| United Kingdom | 8,920 |
| Australia | 6,220 |
| France | 3,337 |
| Germany | 15 |

| website | usable articles |
| --- | --- |
| tribune.com.pk | 8,700 |
| sciencedaily.com | 8,139 |
| bbc.com | 7,933 |
| cnbc.com | 7,750 |
| techcrunch.com | 7,011 |
| cbsnews.com | 6,234 |
| abc.net.au | 6,220 |
| theverge.com | 5,561 |
| france24.com | 3,337 |
| theguardian.com | 728 |
| dawn.com | 322 |
| bbc.co.uk | 259 |
| dw.com | 15 |
| epaper.dawn.com | 1 |

## Summaries (AI-generated, not checked by a person)
- Eligible for summarizing (usable and not a near-duplicate): **60,159**
- Summaries done: **58,843**
- Average summary length: 14.9 words

| status | rows |
| --- | --- |
| done | 58,843 |
| skipped | 1,316 |

| status | reason | rows |
| --- | --- | --- |
| skipped | description too short | 1,095 |
| skipped | no description | 221 |

| model | summaries |
| --- | --- |
| gemini-3.5-flash-lite | 58,843 |

## Notes
- Summaries were written by an AI model from the article description. They can contain mistakes. Check the samples file before using them.
- Description text was sent to the Google Gemini API.
- Some usable articles are not English (for example many France24 pages).