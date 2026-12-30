"""Pure checks for server responses. Never trust a callback payload as evidence."""

import math
from urllib.parse import urlsplit

NAMES = ("piarflow", "tgrass", "botohub")


def flagged(d):
    return isinstance(d, dict) and any(
        d.get(k) for k in ("is_fake", "fake", "blocked", "is_blocked", "fraud")
    )


def clean(d):
    return (
        isinstance(d, dict)
        and not flagged(d)
        and not d.get("error")
        and d.get("paid", True) is True
        and d.get("counted", True) is True
        and d.get("skip", False) is False
        and d.get("success", True) is True
        and d.get("status")
        not in ("not_counted", "error", "failed", "blocked", "no_offers")
    )


def positive(v):
    return type(v) in (float, int) and math.isfinite(v) and v > 0


def url(v):
    if (
        not isinstance(v, str)
        or len(v) > 1500
        or not v.startswith("https://")
        or any(c.isspace() for c in v)
    ):
        return False
    parsed = urlsplit(v)
    return bool(parsed.hostname and not parsed.username and not parsed.password)


def issued(p, d, boost):
    if not clean(d):
        return {}
    if p == "botohub":
        rows = d.get("tasks")
        if (
            d.get("completed") is not False
            or d.get("skip") is not False
            or d.get("status", "ok") != "ok"
        ):
            return {}
        if boost:
            return (
                {rows[0]: None}
                if isinstance(rows, list) and len(rows) == 1 and url(rows[0])
                else {}
            )
    elif p == "tgrass":
        if d.get("status") != "not_ok":
            return {}
        rows = d.get("offers")
    elif p == "piarflow":
        if d.get("status") != "ok":
            return {}
        rows = d.get("sponsors")
    else:
        return {}
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        return {}
    links = {}
    paid = False
    for item in rows:
        if not clean(item):
            return {}
        link = item.get("url" if p == "botohub" else "link")
        if not url(link) or link in links:
            return {}
        if p == "botohub":
            if item.get("completed") is True:
                continue
            key = item.get("resource_id")
            if (
                item.get("completed") is not False
                or not isinstance(key, str)
                or not key.strip()
            ):
                return {}
            paid = True
        elif p == "tgrass":
            if item.get("subscribed") is True:
                continue
            key = item.get("offer_id")
            if item.get("subscribed") is not False or type(key) is not int or key <= 0:
                return {}
            paid |= positive(item.get("price"))
        else:
            if item.get("status") == "subscribed":
                continue
            if item.get("status") != "unsubscribed":
                return {}
            key = None
            paid |= positive(item.get("price"))
        if key is not None and key in links.values():
            return {}
        links[link] = key
    return links if paid else {}


def valid_result(data, links):
    if not clean(data) or data.get("status") != "ok":
        return False
    rows = data.get("sponsors")
    return bool(
        links
        and isinstance(rows, list)
        and len(links) == len(rows) == len(set(links))
        and all(
            clean(i)
            and i.get("status") == "subscribed"
            and isinstance(i.get("link"), str)
            and ("price" not in i or positive(i["price"]))
            for i in rows
        )
        and {i["link"] for i in rows} == set(links)
    )


def confirmed(p, boost, offer, links, d):
    expected = issued(p, offer, boost)
    if not links or list(expected) != links or not clean(d):
        return False
    if p == "piarflow":
        return valid_result(d, links)
    if p == "botohub":
        if d.get("skip") is not False or d.get("status", "ok") != "ok":
            return False
        if boost:
            return d.get("prev_success") is True and d.get("prev_outdated") is False
        if d.get("completed") is not True:
            return False
        rows = d.get("tasks")
        urlkey, idkey, done = "url", "resource_id", "completed"
    else:
        if d.get("status") != "ok":
            return False
        rows = d.get("offers")
        urlkey, idkey, done = "link", "offer_id", "subscribed"
    if not isinstance(rows, list) or not rows:
        return False
    seen = {}
    original = offer["tasks" if p == "botohub" else "offers"]
    if len(original) != len(rows):
        return False
    for i in rows:
        if (
            not clean(i)
            or i.get(done) is not True
            or not url(i.get(urlkey))
            or i[urlkey] in seen
        ):
            return False
        if p == "tgrass" and type(i.get(idkey)) is not int:
            return False
        seen[i[urlkey]] = i.get(idkey)
    return seen == {i[urlkey]: i.get(idkey) for i in original} and all(
        seen.get(k) == v for k, v in expected.items()
    )
