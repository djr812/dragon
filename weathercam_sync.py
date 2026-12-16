#!/usr/bin/env python3
"""
Hourly sync of the latest WeatherWall sky cam image to Dragon Touch eCalendar.
- Uploads during daylight (sunrise to sunset for Ferny Grove, Brisbane).
- Skips cleanly if WeatherWall returns its overnight SVG placeholder.
- Converts JPEG -> WebP with Content-MD5 and uploads via temporary AWS STS creds.
- Registers the photo, looks up its photoId, and deletes ONLY the previous sky cam photo.
- Outside daylight, deletes the last sky cam photo unless WEATHERCAM_KEEP_OVERNIGHT=1.
"""

import argparse
import base64
import hashlib
import io
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

import boto3
import httpx
from astral import LocationInfo
from astral.sun import sun
from PIL import Image

import ecalendar

BASE_DIR = Path(__file__).resolve().parent
STATE_PATH = BASE_DIR / "weathercam_state.json"

TZ = ZoneInfo("Australia/Brisbane")
LOCATION = LocationInfo("Ferny Grove", "Australia", "Australia/Brisbane", -27.4028, 152.9282)

CAM_URL = os.getenv("WEATHERCAM_URL", "http://127.0.0.1:8050/api/cam/latest")
ALBUM_ID = os.getenv("WEATHERCAM_ALBUM_ID", "2073209315664936962")
USER_ID = os.getenv("WEATHERCAM_USER_ID", "2072447940352847874")
KEEP_OVERNIGHT = os.getenv("WEATHERCAM_KEEP_OVERNIGHT", "0").lower() in ("1", "true", "yes")


def load_state() -> Dict[str, Any]:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(state: Dict[str, Any]) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def is_daylight(now_local: datetime) -> bool:
    s = sun(LOCATION.observer, date=now_local.date(), tzinfo=TZ)
    return s["sunrise"] <= now_local <= s["sunset"]


def fetch_and_convert_webp() -> Optional[tuple[bytes, str]]:
    with httpx.Client(timeout=15) as client:
        res = client.get(f"{CAM_URL}?t={int(time.time())}")
        res.raise_for_status()

    ctype = (res.headers.get("content-type") or "").lower()
    if "svg" in ctype or not ctype.startswith(("image/jpeg", "image/png", "image/webp")):
        print(f"Skipping upload — endpoint returned non-photo content-type: {ctype or 'unknown'}")
        return None

    img = Image.open(io.BytesIO(res.content))
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")

    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=88, method=4)
    webp_bytes = buf.getvalue()
    md5_b64 = base64.b64encode(hashlib.md5(webp_bytes).digest()).decode("ascii")
    return webp_bytes, md5_b64


def get_sts_credentials(device_id: str) -> Dict[str, Any]:
    with httpx.Client(timeout=15) as client:
        res = client.get(
            f"{ecalendar.API_BASE}/app/user/userPhotoAlbum/assumeGivenRole/new",
            headers=ecalendar._get_headers(),
            params={"deviceId": device_id},
        )
        res.raise_for_status()
        body = res.json()
    if body.get("code") != 200 or not body.get("data"):
        raise RuntimeError(f"STS credential request failed: {body}")
    return body["data"]


def upload_to_s3(creds: Dict[str, Any], s3_key: str, webp_bytes: bytes, md5_b64: str) -> str:
    s3 = boto3.client(
        "s3",
        region_name=creds.get("region", "us-east-1"),
        aws_access_key_id=creds["accessKeyId"],
        aws_secret_access_key=creds["secretAccessKey"],
        aws_session_token=creds["sessionToken"],
    )
    bucket = creds.get("bucketName", "ecalendar")
    s3.put_object(
        Bucket=bucket,
        Key=s3_key,
        Body=webp_bytes,
        ContentType="image/webp",
        ContentMD5=md5_b64,
    )
    return f"https://{bucket}.s3.amazonaws.com/{s3_key}"


def register_photo(photo_url: str, size_bytes: int, now_utc: datetime) -> None:
    payload = {
        "userPhotoList": [
            {
                "photoUrl": photo_url,
                "title": "",
                "trafficUsage": round(size_bytes / (1024 * 1024), 6),
                "coverImage": None,
                "fileType": 1,
                "isOriginalImage": 0,
                "x": 0.0,
                "y": 0.0,
                "keyArea": None,
                "shootingTime": now_utc.strftime("%Y-%m-%d %H:%M:%S"),
            }
        ],
        "photoAlbumIdList": [ALBUM_ID],
    }
    with httpx.Client(timeout=15) as client:
        res = client.post(
            f"{ecalendar.API_BASE}/app/user/userPhotoAlbum/v2/addUserPhoto",
            headers=ecalendar._get_headers(),
            json=payload,
        )
        res.raise_for_status()
        body = res.json()
    if body.get("code") != 200:
        raise RuntimeError(f"addUserPhoto failed: {body}")


def find_photo_id(device_id: str, filename: str) -> Optional[str]:
    with httpx.Client(timeout=15) as client:
        res = client.get(
            f"{ecalendar.API_BASE}/app/user/userPhotoAlbum/v2/getUserPhotoListCdn",
            headers=ecalendar._get_headers(),
            params={
                "deviceId": device_id,
                "photoAlbumId": ALBUM_ID,
                "pageNum": 1,
                "pageSize": 20,
            },
        )
        res.raise_for_status()
        body = res.json()

    for item in body.get("rows") or []:
        if filename in str(item.get("photoUrl") or ""):
            return str(item["photoId"])
    return None


def delete_photo(device_id: str, photo_id: str) -> None:
    payload = {"photoIdList": [photo_id], "deviceId": device_id}
    with httpx.Client(timeout=15) as client:
        res = client.post(
            f"{ecalendar.API_BASE}/app/user/userPhotoAlbum/v2/deleteUserPhoto",
            headers=ecalendar._get_headers(),
            json=payload,
        )
        res.raise_for_status()
        body = res.json()
    if body.get("code") != 200:
        raise RuntimeError(f"deleteUserPhoto failed: {body}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync WeatherWall sky cam to Dragon Touch eCalendar.")
    parser.add_argument("--force", action="store_true", help="Upload even outside sunrise/sunset.")
    parser.add_argument("--delete-only", action="store_true", help="Delete the last tracked sky cam photo and exit.")
    args = parser.parse_args()

    device_id = ecalendar._get_device_id()
    state = load_state()
    old_photo_id = state.get("last_photo_id")

    if args.delete_only:
        if old_photo_id:
            delete_photo(device_id, old_photo_id)
            state["last_photo_id"] = None
            state["last_deleted_at"] = datetime.now(TZ).isoformat(timespec="seconds")
            save_state(state)
            print(f"Deleted tracked sky cam photo: {old_photo_id}")
        else:
            print("No tracked sky cam photo to delete.")
        return

    now_local = datetime.now(TZ)
    now_utc = datetime.now(timezone.utc)

    if not args.force and not is_daylight(now_local):
        if KEEP_OVERNIGHT:
            print(f"[{now_local.strftime('%H:%M')}] Outside daylight — keeping previous photo overnight.")
            return
        if old_photo_id:
            delete_photo(device_id, old_photo_id)
            state["last_photo_id"] = None
            state["last_deleted_at"] = now_local.isoformat(timespec="seconds")
            save_state(state)
            print(f"[{now_local.strftime('%H:%M')}] Outside daylight — removed previous sky cam photo ({old_photo_id}).")
        else:
            print(f"[{now_local.strftime('%H:%M')}] Outside daylight — nothing to do.")
        return

    print(f"[{now_local.strftime('%H:%M')}] Fetching and converting {CAM_URL} ...")
    converted = fetch_and_convert_webp()
    if converted is None:
        return
    webp_bytes, md5_b64 = converted

    filename = f"{int(time.time() * 1_000_000)}.webp"
    s3_key = f"user/photos/{device_id}/{ALBUM_ID}/{USER_ID}/{now_utc.strftime('%Y/%m')}/{filename}"

    print(f"Uploading {len(webp_bytes) / 1024:.1f} KB WebP to S3 ...")
    creds = get_sts_credentials(device_id)
    photo_url = upload_to_s3(creds, s3_key, webp_bytes, md5_b64)

    print("Registering photo in Dragon Touch album ...")
    register_photo(photo_url, len(webp_bytes), now_utc)

    time.sleep(1.5)
    new_photo_id = find_photo_id(device_id, filename)
    print(f"Registered photoId: {new_photo_id or '(not found yet — check album)'}")

    if old_photo_id and old_photo_id != new_photo_id:
        print(f"Deleting previous sky cam photo: {old_photo_id} ...")
        delete_photo(device_id, old_photo_id)

    state.update({
        "album_id": ALBUM_ID,
        "last_photo_id": new_photo_id,
        "last_filename": filename,
        "last_uploaded_at": now_local.isoformat(timespec="seconds"),
    })
    save_state(state)
    print("WeatherCam sync complete.")


if __name__ == "__main__":
    main()
