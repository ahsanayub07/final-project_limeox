"""Runs ONE batch in its own process:  python -m src.scraper.run_batch --batch-id N"""
import argparse
import sys

from scrapy.crawler import CrawlerProcess

from src.common.config import ROOT, load_config
from src.common.helpers import collection_settings
from src.scraper.spiders import NewsSpider


def build_settings(cfg, batch_id):
    sc = cfg["scraper"]
    at = sc.get("autothrottle", {})
    coll = collection_settings(cfg)
    log_dir = ROOT / cfg["logging"]["directory"]
    log_dir.mkdir(parents=True, exist_ok=True)
    return {
        "BOT_NAME": "news_research_bot",
        "USER_AGENT": sc["user_agent"],
        "ROBOTSTXT_OBEY": bool(sc.get("obey_robots_txt", True)),
        "CONCURRENT_REQUESTS": sc["global_concurrency"],
        "CONCURRENT_REQUESTS_PER_DOMAIN": sc["per_domain_concurrency"],
        "DOWNLOAD_DELAY": (sc["download_delay_min"] + sc["download_delay_max"]) / 2,
        "RANDOMIZE_DOWNLOAD_DELAY": True,
        "DOWNLOAD_TIMEOUT": sc["download_timeout"],
        "DOWNLOAD_MAXSIZE": 5 * 1024 * 1024,
        "RETRY_ENABLED": True,
        "RETRY_TIMES": sc["max_retries"],
        "RETRY_HTTP_CODES": [500, 502, 503, 504, 522, 524, 408],   # 429 is NOT retried immediately
        "AUTOTHROTTLE_ENABLED": bool(at.get("enabled", True)),
        "AUTOTHROTTLE_START_DELAY": at.get("start_delay", 2),
        "AUTOTHROTTLE_MAX_DELAY": at.get("max_delay", 30),
        "AUTOTHROTTLE_TARGET_CONCURRENCY": at.get("target_concurrency", 1.0),
        "COOKIES_ENABLED": False,
        "TELNETCONSOLE_ENABLED": False,
        "CLOSESPIDER_TIMEOUT": coll["batch_timeout_minutes"] * 60,
        "LOG_LEVEL": cfg["logging"]["level"],
        "LOG_FILE": str(log_dir / f"scrapy_batch_{batch_id:05d}.log"),
        "DOWNLOADER_MIDDLEWARES": {"src.scraper.middlewares.DomainPauseMiddleware": 560},
        "ITEM_PIPELINES": {"src.scraper.pipelines.PostgresPipeline": 300},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch-id", type=int, required=True)
    args = ap.parse_args()
    cfg = load_config()
    process = CrawlerProcess(settings=build_settings(cfg, args.batch_id))
    process.crawl(NewsSpider, batch_id=args.batch_id)
    process.start()


if __name__ == "__main__":
    sys.exit(main())