"""Redis ve Bellek-içi (Test) kayan pencere durum depoları (Bölüm 9.7).

[ÖĞREN] Anahtar şeması:
  - `anom:base:{sensor_id}:{band_bucket}`   -> Kayan pencere (son W kare JSON listesi)
  - `anom:active:{sensor_id}:{band_bucket}` -> Aktif jamming kaydı (JSON)
  - `anom:buckets:{sensor_id}`              -> Sensör için izlenen bant kovaları (Redis Set)
"""

from __future__ import annotations

from dataclasses import asdict
import json

import redis

from anomaly_svc.ports import ActiveAnomalyState, AnomalyStateStorePort, WindowSample


class InMemoryAnomalyStore(AnomalyStateStorePort):
    """Birim testler ve Altın Senaryo (Golden Scenario) değerlendirmesi için deterministik depo."""

    def __init__(self) -> None:
        self._windows: dict[tuple[str, str], list[WindowSample]] = {}
        self._active: dict[tuple[str, str], ActiveAnomalyState] = {}
        self._buckets: dict[str, set[str]] = {}

    def append_window_sample(
        self,
        sensor_id: str,
        band_bucket: str,
        sample: WindowSample,
        max_len: int,
        ttl_sec: int,
    ) -> list[WindowSample]:
        del ttl_sec
        key = (sensor_id, band_bucket)
        buf = self._windows.setdefault(key, [])
        buf.append(sample)
        if len(buf) > max_len:
            del buf[:-max_len]
        self._buckets.setdefault(sensor_id, set()).add(band_bucket)
        return list(buf)

    def list_tracked_buckets(self, sensor_id: str) -> set[str]:
        return set(self._buckets.get(sensor_id, set()))

    def get_active(self, sensor_id: str, band_bucket: str) -> ActiveAnomalyState | None:
        return self._active.get((sensor_id, band_bucket))

    def save_active(self, state: ActiveAnomalyState, ttl_sec: int) -> None:
        del ttl_sec
        self._active[(state.sensor_id, state.band_bucket)] = state
        self._buckets.setdefault(state.sensor_id, set()).add(state.band_bucket)

    def delete_active(self, sensor_id: str, band_bucket: str) -> None:
        self._active.pop((sensor_id, band_bucket), None)


class RedisAnomalyStore(AnomalyStateStorePort):
    """Üretim Redis kayan pencere deposu."""

    def __init__(self, redis_url: str) -> None:
        self._client = redis.Redis.from_url(redis_url, decode_responses=True)

    @staticmethod
    def _base_key(sensor_id: str, band_bucket: str) -> str:
        return f"anom:base:{sensor_id}:{band_bucket}"

    @staticmethod
    def _active_key(sensor_id: str, band_bucket: str) -> str:
        return f"anom:active:{sensor_id}:{band_bucket}"

    @staticmethod
    def _buckets_key(sensor_id: str) -> str:
        return f"anom:buckets:{sensor_id}"

    def ping(self) -> bool:
        return bool(self._client.ping())

    def append_window_sample(
        self,
        sensor_id: str,
        band_bucket: str,
        sample: WindowSample,
        max_len: int,
        ttl_sec: int,
    ) -> list[WindowSample]:
        bkey = self._base_key(sensor_id, band_bucket)
        skey = self._buckets_key(sensor_id)

        pipe = self._client.pipeline()
        pipe.rpush(bkey, json.dumps(asdict(sample)))
        pipe.ltrim(bkey, -max_len, -1)
        pipe.expire(bkey, ttl_sec)
        pipe.sadd(skey, band_bucket)
        pipe.expire(skey, ttl_sec)
        pipe.lrange(bkey, 0, -1)
        results = pipe.execute()
        raw_items = results[-1]
        return [WindowSample(**json.loads(item)) for item in raw_items]

    def list_tracked_buckets(self, sensor_id: str) -> set[str]:
        return set(self._client.smembers(self._buckets_key(sensor_id)))

    def get_active(self, sensor_id: str, band_bucket: str) -> ActiveAnomalyState | None:
        raw = self._client.get(self._active_key(sensor_id, band_bucket))
        if not raw:
            return None
        return ActiveAnomalyState(**json.loads(raw))

    def save_active(self, state: ActiveAnomalyState, ttl_sec: int) -> None:
        akey = self._active_key(state.sensor_id, state.band_bucket)
        skey = self._buckets_key(state.sensor_id)
        pipe = self._client.pipeline()
        pipe.set(akey, json.dumps(asdict(state)), ex=ttl_sec)
        pipe.sadd(skey, state.band_bucket)
        pipe.expire(skey, ttl_sec)
        pipe.execute()

    def delete_active(self, sensor_id: str, band_bucket: str) -> None:
        self._client.delete(self._active_key(sensor_id, band_bucket))

    def close(self) -> None:
        self._client.close()
