"""Postiz client and proxy endpoints, with HTTP mocked."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.main import app
from backend.services.postiz_client import (
    CLOUD_BASE_URL,
    PostizClient,
    PostizError,
    normalize_base_url,
)


class TestBaseUrl(unittest.TestCase):
    def test_blank_is_cloud(self):
        self.assertEqual(normalize_base_url("  "), CLOUD_BASE_URL)
        self.assertEqual(normalize_base_url(None), CLOUD_BASE_URL)

    def test_self_hosted_origin_gets_api_prefix(self):
        self.assertEqual(
            normalize_base_url("https://postiz.example.com"),
            "https://postiz.example.com/api/public/v1",
        )

    def test_full_base_is_kept(self):
        self.assertEqual(
            normalize_base_url("https://postiz.example.com/api/public/v1/"),
            "https://postiz.example.com/api/public/v1",
        )
        self.assertEqual(normalize_base_url(CLOUD_BASE_URL), CLOUD_BASE_URL)

    def test_rejects_credentials_in_url(self):
        with self.assertRaises(PostizError) as caught:
            normalize_base_url("https://user:secret@postiz.example.com")
        self.assertEqual(caught.exception.code, "bad_url")


def _client(handler):
    return PostizClient("test-key", transport=httpx.MockTransport(handler))


class TestPostizHttpClient(unittest.TestCase):
    def test_lists_only_tiktok_by_default(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.headers["authorization"], "test-key")
            self.assertTrue(request.url.path.endswith("/integrations"))
            return httpx.Response(200, json=[
                {"id": "tt", "name": "Akun TikTok", "identifier": "tiktok", "disabled": False, "profile": "akun"},
                {"id": "yt", "name": "YT", "identifier": "youtube", "disabled": False},
                {"id": "off", "name": "Off", "identifier": "tiktok", "disabled": True},
            ])

        channels = _client(handler).list_integrations(tiktok_only=True)
        self.assertEqual([item["id"] for item in channels], ["tt"])

    def test_upload_then_create_uses_direct_post(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/upload"):
                return httpx.Response(200, json={"id": "media1", "path": "https://uploads.postiz.com/clip.mp4", "status": "ready"})
            seen["body"] = request.read().decode()
            return httpx.Response(200, json=[{"id": "post1"}])

        folder = Path(tempfile.mkdtemp())
        video = folder / "clip.mp4"
        video.write_bytes(b"\x00" * 2000)
        try:
            client = _client(handler)
            uploaded = client.upload_file(video)
            created = client.create_post(
                integration_id="tt",
                provider="tiktok",
                caption="Halo #fyp",
                title="Judul panjang " * 20,
                media_id=uploaded["id"],
                media_path=uploaded["path"],
                publish_type="schedule",
                schedule_at="2026-12-12T15:00:00+07:00",
                privacy_level="SELF_ONLY",
                duet=False,
                stitch=False,
                comment=True,
            )
        finally:
            video.unlink()
            folder.rmdir()

        self.assertEqual(created["publish_type"], "schedule")
        body = seen["body"]
        self.assertIn('"content_posting_method":"DIRECT_POST"', body.replace(" ", ""))
        self.assertIn("SELF_ONLY", body)
        self.assertIn("https://uploads.postiz.com/clip.mp4", body)
        self.assertLessEqual(body.find('"title":"'), body.find("content_posting_method"))
        self.assertNotIn("Judul panjang " * 20, body)

    def test_retries_once_on_5xx(self):
        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            if calls["n"] == 1:
                return httpx.Response(502, text="down")
            return httpx.Response(200, json=[])

        self.assertEqual(_client(handler).list_integrations(), [])
        self.assertEqual(calls["n"], 2)

    def test_invalid_key_and_rate_limit_messages(self):
        def unauthorized(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, text="nope")

        with self.assertRaises(PostizError) as denied:
            _client(unauthorized).list_integrations()
        self.assertEqual(denied.exception.code, "invalid_key")
        self.assertIn("tidak valid", denied.exception.message)

        def limited(request: httpx.Request) -> httpx.Response:
            return httpx.Response(429, text="slow down")

        with self.assertRaises(PostizError) as limited_err:
            _client(limited).list_integrations()
        self.assertEqual(limited_err.exception.code, "rate_limit")
        self.assertIn("per jam", limited_err.exception.message)

    def test_schedule_requires_a_time(self):
        client = PostizClient("test-key", transport=httpx.MockTransport(lambda request: httpx.Response(200, json={})))
        with self.assertRaises(PostizError) as caught:
            client.create_post(
                integration_id="tt",
                provider="tiktok",
                caption="x",
                title="x",
                media_id="m",
                media_path="https://uploads.postiz.com/a.mp4",
                publish_type="schedule",
                schedule_at="",
                privacy_level="PUBLIC_TO_EVERYONE",
                duet=False,
                stitch=False,
                comment=True,
            )
        self.assertIn("Waktu jadwal", caught.exception.message)


class TestEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_channels_endpoint(self):
        with patch.object(PostizClient, "list_integrations", return_value=[{"id": "tt", "name": "Akun", "identifier": "tiktok", "picture": "", "profile": "akun"}]):
            response = self.client.post("/api/postiz/channels", json={"api_key": "secret", "tiktok_only": True})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["channels"][0]["id"], "tt")
        self.assertNotIn("secret", response.text)

    def test_channels_empty_tiktok_message(self):
        with patch.object(PostizClient, "list_integrations", return_value=[]):
            response = self.client.post("/api/postiz/channels", json={"api_key": "secret"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("TikTok", response.json()["message"])

    def test_publish_missing_channel(self):
        response = self.client.post("/api/postiz/publish", json={
            "api_key": "secret",
            "integration_id": "",
            "download_url": "/api/download-rendered/clip.mp4",
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("channel", response.json()["detail"].lower())

    def test_publish_uploads_and_posts(self):
        with patch("backend.routers.postiz.resolve_export_file", return_value=Path("clip.mp4")), \
             patch.object(PostizClient, "upload_file", return_value={"id": "m", "path": "https://uploads.postiz.com/clip.mp4"}) as upload, \
             patch.object(PostizClient, "create_post", return_value={"publish_type": "now", "id": "p1"}) as create:
            response = self.client.post("/api/postiz/publish", json={
                "api_key": "secret",
                "integration_id": "tt",
                "provider": "tiktok",
                "download_url": "/api/download-rendered/clip.mp4?title=Halo",
                "caption": "Halo #fyp",
                "title": "Halo",
                "publish_type": "now",
                "privacy_level": "SELF_ONLY",
            })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        upload.assert_called_once()
        self.assertEqual(create.call_args.kwargs["privacy_level"], "SELF_ONLY")
        self.assertEqual(create.call_args.kwargs["media_id"], "m")

    def test_missing_export_is_404(self):
        response = self.client.post("/api/postiz/publish", json={
            "api_key": "secret",
            "integration_id": "tt",
            "download_url": "/api/download-rendered/does-not-exist.mp4",
            "publish_type": "now",
        })
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
