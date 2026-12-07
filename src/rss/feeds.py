"""Reads the feed list from config/feeds.yaml."""
import yaml

from src.common.config import ROOT


def load_feeds(cfg: dict, include_disabled: bool = False) -> list:
    path = ROOT / cfg["feeds"]["feeds_file"]
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    result, seen = [], set()
    for item in data.get("feeds") or []:
        url = (item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        enabled = bool(item.get("enabled", True))
        if enabled or include_disabled:
            result.append({
                "name": item.get("name") or url,
                "url": url,
                "type": item.get("type") or "publisher",
                "source": item.get("source"),
                "enabled": enabled,
            })
    return result