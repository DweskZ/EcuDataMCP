import time

from helpers.cache import TtlCache
from helpers.response_contract import stale_responses


def test_ttl_cache_get_set():
    cache = TtlCache(ttl_seconds=60)
    assert cache.get("k") is None
    cache.set("k", {"ok": True})
    assert cache.get("k") == {"ok": True}


def test_ttl_cache_expires():
    cache = TtlCache(ttl_seconds=0.01)
    cache.set("k", 1)
    time.sleep(0.02)
    assert cache.get("k") is None


def test_ttl_cache_set_drops_expired_entries_before_live_ones():
    cache = TtlCache(ttl_seconds=60, max_entries=2)
    cache.set("fresh", 1)
    # Already expired: must be the one evicted, not the live "fresh" entry.
    cache._store["stale"] = (time.monotonic() - 1, 2)

    cache.set("new", 3)

    assert cache.get("fresh") == 1
    assert cache.get("new") == 3
    assert cache.get("stale") is None
    assert len(cache._store) == 2


def test_ttl_cache_set_drops_oldest_when_nothing_expired():
    cache = TtlCache(ttl_seconds=60, max_entries=2)
    cache.set("first", 1)
    cache.set("second", 2)

    cache.set("third", 3)

    assert cache.get("first") is None
    assert cache.get("second") == 2
    assert cache.get("third") == 3


def test_refreshing_a_key_in_a_full_cache_keeps_the_other_fallbacks():
    cache = TtlCache(ttl_seconds=0.01, max_entries=3)
    for key in "abc":
        cache.set(key, key)
    time.sleep(0.02)
    cache.set("a", "nuevo")
    assert cache.serve_stale("b", OSError("caída")) == "b"
    assert cache.serve_stale("c", OSError("caída")) == "c"


def test_a_disk_cache_with_another_shape_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setattr("helpers.cache.data_dir", lambda: tmp_path)
    monkeypatch.setenv("ECUADOR_MCP_DISK_CACHE", "1")
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "x.json").write_text("[]", encoding="utf-8")
    assert TtlCache(persist="x").get("k") is None


def test_a_down_source_is_not_retried_for_a_minute(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("helpers.cache.time.time", lambda: now[0])
    notices: list = []
    token = stale_responses.set(notices)
    try:
        cache = TtlCache(ttl_seconds=10)
        cache.set("k", "viejo")
        now[0] += 20
        assert cache.get("k") is None
        assert cache.serve_stale("k", OSError("caída")) == "viejo"
        assert cache.get("k") == "viejo"
        assert len(notices) == 2
        now[0] += 61
        assert cache.get("k") is None
    finally:
        stale_responses.reset(token)


def test_a_value_built_from_an_old_copy_is_not_stored():
    token = stale_responses.set([{"catalogo": "x"}])
    try:
        cache = TtlCache()
        cache.set("k", "derivado")
        assert cache.get("k") is None
    finally:
        stale_responses.reset(token)
