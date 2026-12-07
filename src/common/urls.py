"""URL normalization and SHA-256 fingerprints (conservative: never merges different articles)."""
import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PREFIXES = ("utm_", "at_", "mc_")
TRACKING_KEYS = {
    "fbclid", "gclid", "dclid", "msclkid", "igshid", "yclid", "ocid", "cmpid", "ncid", "taid",
    "xtor", "cmp", "_ga", "_gl", "ref_src", "ref_url", "spm", "s_cid", "sr_share", "smid",
    "smtyp", "guccounter", "guce_referrer", "guce_referrer_sig",
}
DEFAULT_PORTS = {"http": 80, "https": 443}


def normalize_url(url):
    """Returns a cleaned URL, or None if it is not a valid http(s) URL."""
    if not url or not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url.strip())
        scheme = parts.scheme.lower()
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if scheme not in DEFAULT_PORTS or not host:
        return None
    netloc = host.lower()
    if port and port != DEFAULT_PORTS[scheme]:
        netloc += f":{port}"
    pairs = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if k.lower() not in TRACKING_KEYS and not k.lower().startswith(TRACKING_PREFIXES)]
    pairs.sort()
    return urlunsplit((scheme, netloc, parts.path or "/", urlencode(pairs), ""))


def url_fingerprint(normalized_url: str) -> str:
    return hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()


def domain_of(url):
    """Website domain: host in lower case without a leading www."""
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return None
    if not host:
        return None
    host = host.lower()
    return host[4:] if host.startswith("www.") else host