"""Runs the database save in a background thread so downloading is not paused."""
import threading

from twisted.internet.threads import deferToThread

from src.scraper.pipelines import PostgresPipeline


class ThreadedPostgresPipeline(PostgresPipeline):
    _lock = threading.Lock()

    def process_item(self, item, spider=None):
        return deferToThread(self._locked_save, item, spider)

    def _locked_save(self, item, spider):
        with self._lock:
            return super().process_item(item, spider)

    def close_spider(self, spider=None):
        with self._lock:
            super().close_spider(spider)