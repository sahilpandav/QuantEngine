"""Exact-query Yahoo daily snapshots with Parquet bars and action metadata."""

import hashlib
import json
import os
import tempfile
from datetime import date
from pathlib import Path

from quantengine.dataset import summarize_candles
from quantengine.storage import load_parquet, save_parquet
from quantengine.yahoo import (CorporateAction, YahooDailyData,
                               _validate_yahoo_request, fetch_yahoo_daily)


def cached_yahoo_daily(
    symbol: str, start: date, end: date, cache_dir: str | Path, *,
    auto_adjust: bool = True, refresh: bool = False,
) -> YahooDailyData:
    """Reuse a validated immutable-range snapshot unless refresh is requested."""
    _validate_yahoo_request(symbol, start, end, auto_adjust)
    key = json.dumps(["yahoo-daily-v1", symbol, start.isoformat(),
                      end.isoformat(), auto_adjust])
    digest = hashlib.sha256(key.encode("ascii")).hexdigest()[:20]
    base = Path(cache_dir) / f"{symbol.replace('^', '_')}-{digest}"
    bars_path = Path(f"{base}.parquet")
    manifest_path = Path(f"{base}.json")
    if bars_path.exists() and manifest_path.exists() and not refresh:
        candles = load_parquet(bars_path)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("query") != key or manifest.get("content_sha256") != summarize_candles(candles).content_sha256:
            raise ValueError("Yahoo cache manifest does not match stored candles")
        actions = [CorporateAction(date.fromisoformat(item["session"]),
                                   float(item["dividend"]), float(item["split_ratio"]))
                   for item in manifest["actions"]]
        return YahooDailyData(candles, actions)

    data = fetch_yahoo_daily(symbol, start, end, auto_adjust=auto_adjust)
    manifest = {
        "query": key,
        "content_sha256": summarize_candles(data.candles).content_sha256,
        "actions": [
            {"session": item.session.isoformat(), "dividend": item.dividend,
             "split_ratio": item.split_ratio}
            for item in data.actions
        ],
    }
    save_parquet(bars_path, data.candles)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=manifest_path.parent,
            prefix=".quantengine-", suffix=".json", delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(manifest, temporary, sort_keys=True)
        os.replace(temporary_path, manifest_path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return data
