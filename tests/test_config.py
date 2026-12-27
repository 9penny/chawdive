import http.client
import os
import unittest
from unittest.mock import patch

import launch


class ConfigTest(unittest.TestCase):
    def setUp(self):
        # Keep OS settings needed for Windows home and TLS context discovery.
        env = patch.dict(
            os.environ,
            {"CHAWDIVE_BASE_URL": "", "CHAWDIVE_MODEL": "", "CHAWDIVE_API_KEY": ""},
        )
        env.start()
        self.addCleanup(env.stop)

    def test_opt_in(self):
        with (
            patch("pathlib.Path.is_file", return_value=False),
        ):
            self.assertEqual(launch.settings(), {})
        for bad in [
            "",
            "ftp://example.invalid",
            "http://user:pw@localhost:8080/v1",
            "http://localhost/v1?secret=123",
        ]:
            with self.assertRaises(ValueError):
                launch.endpoint({"model": "demo", "base_url": bad})

    def test_custom_endpoint(self):
        with patch.dict(
            os.environ,
            {
                "CHAWDIVE_BASE_URL": "https://example.invalid/v1/",
                "CHAWDIVE_MODEL": "demo",
            },
        ):
            c, route = launch.endpoint(launch.settings())
            self.assertIsInstance(c, http.client.HTTPSConnection)
            self.assertEqual(route, "/v1/chat/completions")
            self.assertEqual(c.host, "example.invalid")
            c.close()

    def test_vision_request(self):
        with (
            patch.dict(
                os.environ,
                {
                    "CHAWDIVE_BASE_URL": "http://127.0.0.1:8000/v1",
                    "CHAWDIVE_MODEL": "demo",
                },
            ),
            patch("http.client.HTTPConnection") as http,
        ):
            conn = http.return_value
            conn.getresponse.return_value.status = 200
            conn.getresponse.return_value.read.return_value = (
                b'{"choices":[{"message":{"content":"ok"}}]}'
            )
            self.assertEqual(launch.ask("hello", "image"), "ok")
            method, path, body, headers = conn.request.call_args.args
            self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
            self.assertIn("data:image/jpeg;base64,image", body)
            self.assertNotIn("Authorization", headers)
            self.assertNotIn("enable_thinking", body)
