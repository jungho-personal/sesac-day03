#!/usr/bin/env python3
"""Download Starbucks Korea's public store locator data with resumable checkpoints."""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any


BASE_URL = "https://www.starbucks.co.kr"
STORE_PAGE = f"{BASE_URL}/store/store_map.do"
SIDO_ENDPOINT = f"{BASE_URL}/store/getSidoList.do"
STORE_ENDPOINT = f"{BASE_URL}/store/getStore.do"

FEATURE_LABELS = {
    "T01": "Drive-through",
    "T03": "Starbucks Reserve",
    "T12": "Community Store",
    "T27": "Walk-through",
    "T09": "Parking",
    "T30": "Blonde",
    "T05": "Fizzio",
    "T22": "Nitro Cold Brew",
    "T21": "Cashless Store",
    "T36": "Food Hygiene Grade Certification",
    "T43": "Delivers",
    "Z9999": "Closes after 21:00",
    "T64": "Fast Serve",
    "T20": "Cold Brew",
    "T04": "Espresso",
    "T48": "Eco Store",
    "P01": "EV Charger",
    "P02": "Pet Zone",
    "P03": "Dog Hook",
    "P04": "Tumbler Washer",
    "WHCROAD": "Highway Rest Area",
}

CSV_FIELDS = [
    "store_code",
    "business_code",
    "store_name",
    "sido_code",
    "sido_name",
    "gugun_code",
    "gugun_name",
    "road_address",
    "lot_address",
    "telephone",
    "delivery_phone",
    "fax",
    "latitude",
    "longitude",
    "opening_date",
    "parking_info",
    "store_area_code",
    "store_area_name",
    "new_store_flag",
    "my_siren_order_store_yn",
    "highway_rest_area_flag",
    "feature_codes",
    "features",
    "default_image_url",
    "additional_image_url",
    "raw_api_json",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def build_features(record: dict[str, Any]) -> tuple[list[str], list[str]]:
    codes = [code for code in str(record.get("theme_state") or "").split("@") if code]
    if record.get("whcroad_yn") and "WHCROAD" not in codes:
        codes.append("WHCROAD")
    labels = [FEATURE_LABELS[code] for code in codes if code in FEATURE_LABELS]
    return codes, labels


def csv_row(record: dict[str, Any]) -> dict[str, str]:
    codes, labels = build_features(record)
    return {
        "store_code": str(record.get("s_code") or ""),
        "business_code": str(record.get("s_biz_code") or ""),
        "store_name": str(record.get("s_name") or ""),
        "sido_code": str(record.get("sido_code") or ""),
        "sido_name": str(record.get("sido_name") or ""),
        "gugun_code": str(record.get("gugun_code") or ""),
        "gugun_name": str(record.get("gugun_name") or ""),
        "road_address": str(record.get("doro_address") or ""),
        "lot_address": str(record.get("addr") or ""),
        "telephone": str(record.get("tel") or ""),
        "delivery_phone": str(record.get("dlvry_call_cntr_phno") or ""),
        "fax": str(record.get("fax") or ""),
        "latitude": str(record.get("lat") or ""),
        "longitude": str(record.get("lot") or ""),
        "opening_date": str(record.get("open_dt") or ""),
        "parking_info": str(record.get("park_info") or ""),
        "store_area_code": str(record.get("store_area_code") or ""),
        "store_area_name": str(record.get("store_area_name") or ""),
        "new_store_flag": str(record.get("new_state") or ""),
        "my_siren_order_store_yn": str(record.get("my_siren_order_store_yn") or ""),
        "highway_rest_area_flag": str(record.get("whcroad_yn") or ""),
        "feature_codes": "|".join(codes),
        "features": "|".join(labels),
        "default_image_url": absolute_image_url(record.get("defaultimage")),
        "additional_image_url": absolute_image_url(record.get("etcimage")),
        "raw_api_json": json.dumps(record, ensure_ascii=False, separators=(",", ":")),
    }


def absolute_image_url(value: Any) -> str:
    if not value:
        return ""
    value = str(value)
    if value.startswith(("http://", "https://")):
        return value
    return "https://image.istarbucks.co.kr" + (value if value.startswith("/") else "/" + value)


def write_csv(path: Path, stores: dict[str, dict[str, Any]]) -> None:
    rows = [csv_row(record) for record in stores.values()]
    rows.sort(key=lambda row: (row["sido_code"], row["gugun_code"], row["store_name"], row["store_code"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


class StarbucksClient:
    def __init__(self, timeout: float, retries: int) -> None:
        self.timeout = timeout
        self.retries = retries
        self.cookies = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))

    def request(self, url: str, data: dict[str, Any] | None = None) -> bytes:
        encoded = None
        if data is not None:
            encoded = urllib.parse.urlencode(data).encode("utf-8")
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Referer": STORE_PAGE,
            "Origin": BASE_URL,
            "X-Requested-With": "XMLHttpRequest",
        }
        if encoded is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
        last_error: Exception | None = None
        for attempt in range(self.retries):
            req = urllib.request.Request(url, data=encoded, headers=headers, method="POST" if encoded is not None else "GET")
            try:
                with self.opener.open(req, timeout=self.timeout) as response:
                    body = response.read()
                    if response.status != 200:
                        raise RuntimeError(f"HTTP {response.status} from {url}")
                    return body
            except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
                last_error = exc
                if attempt + 1 < self.retries:
                    delay = min(30.0, (2**attempt) + random.random())
                    print(f"Request failed ({exc}); retrying in {delay:.1f}s", file=sys.stderr)
                    time.sleep(delay)
        raise RuntimeError(f"Request failed after {self.retries} attempts: {url}: {last_error}")

    def json_post(self, url: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        raw = self.request(url, data or {})
        try:
            parsed = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Expected JSON from {url}, got an invalid response") from exc
        if not isinstance(parsed, dict):
            raise RuntimeError(f"Unexpected response shape from {url}")
        return parsed

    def get_regions(self) -> list[dict[str, str]]:
        payload = self.json_post(SIDO_ENDPOINT)
        regions = payload.get("list")
        if not isinstance(regions, list) or not regions:
            raise RuntimeError("The Sido endpoint returned no regions")
        return [
            {"code": str(item["sido_cd"]), "name": str(item["sido_nm"])}
            for item in regions
            if item.get("sido_cd") and item.get("sido_nm")
        ]

    def get_region_stores(self, region_code: str) -> list[dict[str, Any]]:
        nonce = f"{random.randrange(10**10):010d}"
        params = {
            "in_biz_cds": "0",
            "in_scodes": "0",
            "ins_lat": "37.56682",
            "ins_lng": "126.97865",
            "search_text": "",
            "p_sido_cd": region_code,
            "p_gugun_cd": "",
            "isError": "true",
            "in_distance": "0",
            "in_biz_cd": "",
            "iend": "1000",
            "searchType": "C",
            "set_date": "",
            "rndCod": nonce,
        }
        payload = self.json_post(f"{STORE_ENDPOINT}?r={nonce}", params)
        records = payload.get("list")
        if not isinstance(records, list):
            raise RuntimeError(f"Store endpoint returned no list for region {region_code}")
        cleaned = [record for record in records if isinstance(record, dict) and record.get("s_code")]
        if records and not cleaned:
            raise RuntimeError(f"Store endpoint returned records without store codes for {region_code}")
        return cleaned


def load_existing_csv(path: Path) -> dict[str, dict[str, Any]]:
    stores: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return stores
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            code = (row.get("store_code") or "").strip()
            if not code:
                continue
            raw = row.get("raw_api_json") or ""
            try:
                record = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                record = {}
            if not record:
                record = {
                    "s_code": code,
                    "s_biz_code": row.get("business_code", ""),
                    "s_name": row.get("store_name", ""),
                    "sido_code": row.get("sido_code", ""),
                    "sido_name": row.get("sido_name", ""),
                    "gugun_code": row.get("gugun_code", ""),
                    "gugun_name": row.get("gugun_name", ""),
                    "doro_address": row.get("road_address", ""),
                    "addr": row.get("lot_address", ""),
                    "tel": row.get("telephone", ""),
                    "lat": row.get("latitude", ""),
                    "lot": row.get("longitude", ""),
                    "theme_state": "@".join(filter(None, (row.get("feature_codes") or "").split("|"))),
                }
            stores[code] = record
    return stores


def load_checkpoint(path: Path) -> tuple[dict[str, dict[str, Any]], set[str], dict[str, int]]:
    if not path.exists():
        return {}, set(), {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        records = payload.get("stores", {})
        if not isinstance(records, dict):
            raise ValueError("checkpoint stores is not an object")
        stores = {str(code): record for code, record in records.items() if isinstance(record, dict)}
        completed = {str(code) for code in payload.get("completed_sido_codes", [])}
        counts = {str(code): int(count) for code, count in payload.get("region_counts", {}).items()}
        return stores, completed, counts
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"Could not read checkpoint ({exc}); recovering from the CSV if available", file=sys.stderr)
        return {}, set(), {}


def save_progress(
    checkpoint_path: Path,
    csv_path: Path,
    stores: dict[str, dict[str, Any]],
    completed_regions: set[str],
    region_counts: dict[str, int],
    regions: list[dict[str, str]],
) -> None:
    # The checkpoint is written first. If the process stops before the CSV replace,
    # the next run can rebuild the CSV from the checkpoint without refetching data.
    payload = {
        "source": STORE_PAGE,
        "api_endpoint": "/store/getStore.do",
        "updated_at": utc_now(),
        "completed_sido_codes": sorted(completed_regions),
        "regions": regions,
        "region_counts": region_counts,
        "store_count": len(stores),
        "stores": stores,
    }
    atomic_write_json(checkpoint_path, payload)
    write_csv(csv_path, stores)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="starbucks-stores.csv", help="CSV output path")
    parser.add_argument("--checkpoint", default="starbucks-stores-checkpoint.json", help="Resume state path")
    parser.add_argument("--timeout", type=float, default=30.0, help="Per-request timeout in seconds")
    parser.add_argument("--retries", type=int, default=5, help="Attempts per request before stopping")
    parser.add_argument("--pause", type=float, default=0.25, help="Pause between region requests")
    parser.add_argument("--refresh", action="store_true", help="Refetch all regions and update saved records")
    args = parser.parse_args()

    csv_path = Path(args.output).resolve()
    checkpoint_path = Path(args.checkpoint).resolve()
    saved_stores = load_existing_csv(csv_path)
    checkpoint_stores, completed_regions, region_counts = load_checkpoint(checkpoint_path)
    stores = {**saved_stores, **checkpoint_stores}
    if args.refresh:
        completed_regions.clear()
        print("Refresh enabled: all regions will be fetched again")

    client = StarbucksClient(timeout=args.timeout, retries=max(1, args.retries))
    client.request(STORE_PAGE)
    regions = client.get_regions()
    if not regions:
        raise RuntimeError("No regions were returned by Starbucks")

    # Remove stale completion markers if the site's region list changes.
    valid_codes = {region["code"] for region in regions}
    completed_regions.intersection_update(valid_codes)
    for region in regions:
        code = region["code"]
        if code in completed_regions:
            print(f"Skipping {region['name']} ({code}); already checkpointed")
            continue
        records = client.get_region_stores(code)
        if not records:
            raise RuntimeError(f"No stores returned for {region['name']} ({code}); leaving it incomplete for resume")
        region_unique: set[str] = set()
        for record in records:
            store_code = str(record["s_code"])
            region_unique.add(store_code)
            stores[store_code] = record
        if len(region_unique) != len(records):
            print(f"Warning: duplicate store codes within {region['name']} response", file=sys.stderr)
        region_counts[code] = len(region_unique)
        completed_regions.add(code)
        save_progress(checkpoint_path, csv_path, stores, completed_regions, region_counts, regions)
        print(f"Saved {region['name']}: {len(region_unique)} stores; total unique stores {len(stores)}")
        if args.pause > 0:
            time.sleep(args.pause)

    # Always refresh the CSV from the checkpointed canonical store set.
    save_progress(checkpoint_path, csv_path, stores, completed_regions, region_counts, regions)
    print(f"Complete: {len(stores)} unique stores across {len(completed_regions)} regions")
    print(f"CSV: {csv_path}")
    print(f"Checkpoint: {checkpoint_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted. Completed regions remain checkpointed; rerun to resume.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as exc:
        print(f"Collection stopped: {exc}", file=sys.stderr)
        raise SystemExit(1)
