"""Offline request-boundary tests. No credentials or live Sefaria account."""

import importlib.util
import json
import os
from pathlib import Path
import runpy
import socket
import unittest
from unittest.mock import MagicMock, patch

import requests


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
ENDPOINT = "/send_note"
SINGLE_REF = True
WRAP_RESULT = True


class NoteProxyTests(unittest.TestCase):
    def setUp(self):
        self.network = patch.object(socket.socket, "connect", side_effect=AssertionError("Unexpected network access"))
        self.network.start()
        self.addCleanup(self.network.stop)
        spec = importlib.util.spec_from_file_location("note_proxy_under_test", APP_PATH)
        self.module = importlib.util.module_from_spec(spec)
        with patch("requests.Session") as session_factory:
            spec.loader.exec_module(self.module)
            session_factory.assert_not_called()
        self.app = self.module.create_app({
            "TESTING": True, "SEFARIA_API_KEY": "synthetic-api-key",
            "SEFARIA_PROXY_TOKEN": "synthetic-proxy-token",
        })
        self.client = self.app.test_client()
        self.payload = {"text": "הערה: a quote \" and newline\n"}
        self.payload.update({"ref": "Genesis 1:1"} if SINGLE_REF else {"refs": ["Genesis 1:1", "Genesis 1:2"]})
        self.headers = {"Authorization": "Bearer synthetic-proxy-token"}

    def fake_upstream(self, body=None, status=200):
        self.factory = patch.object(self.module.requests, "Session")
        factory = self.factory.start()
        self.addCleanup(self.factory.stop)
        session = factory.return_value.__enter__.return_value
        response = session.post.return_value.__enter__.return_value
        response.status_code = status
        if body is None:
            body = json.dumps({"_id": "synthetic-note", "text": self.payload["text"]}, ensure_ascii=False).encode()
        response.iter_content.return_value = [body]
        return factory, session, response

    def post(self, **kwargs):
        return self.client.post(ENDPOINT, json=kwargs.pop("json", self.payload), headers=kwargs.pop("headers", self.headers), **kwargs)

    def test_import_performs_no_network_and_health_is_available(self):
        factory, _, _ = self.fake_upstream()
        self.assertEqual(self.client.get("/").status_code, 200)
        factory.assert_not_called()

    def test_configuration_fails_closed_before_any_upstream_call(self):
        factory, _, _ = self.fake_upstream()
        for key, value in [("SEFARIA_API_KEY", ""), ("SEFARIA_API_KEY", " "), ("SEFARIA_PROXY_TOKEN", ""), ("SEFARIA_PROXY_TOKEN", None)]:
            with self.subTest(key=key, value=value):
                with patch.dict(self.app.config, {key: value}):
                    self.assertEqual(self.post().status_code, 503)
        factory.assert_not_called()

    def test_unauthorized_requests_never_reach_upstream(self):
        factory, _, _ = self.fake_upstream()
        for headers in [{}, {"Authorization": "Basic synthetic-proxy-token"}, {"Authorization": "Bearer wrong"}, {"Authorization": "Bearer é"}]:
            with self.subTest(headers=headers):
                response = self.post(headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertNotIn("synthetic-api-key", response.get_data(as_text=True))
        factory.assert_not_called()

    def test_non_object_and_malformed_json_are_rejected(self):
        factory, _, _ = self.fake_upstream()
        for value in [[], "text", 42, False, None]:
            with self.subTest(value=value):
                self.assertEqual(self.client.post(ENDPOINT, data=json.dumps(value), content_type="application/json", headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post(ENDPOINT, data="{", content_type="application/json", headers=self.headers).status_code, 400)
        factory.assert_not_called()

    def test_invalid_text_and_refs_are_rejected(self):
        factory, _, _ = self.fake_upstream()
        bad_payloads = [{}, {**self.payload, "text": " "}, {**self.payload, "text": 12}]
        if SINGLE_REF:
            bad_payloads += [{**self.payload, "ref": value} for value in [None, "", " ", [], 1]]
        else:
            bad_payloads += [{**self.payload, "refs": value} for value in [None, "Genesis 1:1", [], [""], [None], ["Genesis 1:1", 7]]]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                self.assertEqual(self.post(json=payload).status_code, 400)
        factory.assert_not_called()

    def test_authorized_request_uses_valid_json_and_supported_api_key(self):
        factory, session, _ = self.fake_upstream()
        response = self.post(headers={"Authorization": "bearer synthetic-proxy-token"})
        self.assertEqual(response.status_code, 200)
        args, kwargs = session.post.call_args
        self.assertEqual(args, ("https://www.sefaria.org.il/api/notes/",))
        self.assertEqual(kwargs["data"]["apikey"], "synthetic-api-key")
        sent = json.loads(kwargs["data"]["json"])
        self.assertEqual(sent, {"text": self.payload["text"], "refs": [self.payload["ref"]] if SINGLE_REF else self.payload["refs"], "type": "note", "public": False})
        self.assertEqual(kwargs["timeout"], (5, 20))
        self.assertFalse(kwargs["allow_redirects"])
        self.assertTrue(kwargs["stream"])
        session.post.assert_called_once()
        session.get.assert_not_called()
        factory.return_value.__exit__.assert_called_once()
        session.post.return_value.__exit__.assert_called_once()
        result = response.get_json()
        if WRAP_RESULT:
            self.assertTrue(result["success"])
            self.assertEqual(result["result"]["_id"], "synthetic-note")
        else:
            self.assertEqual(result["_id"], "synthetic-note")

    def test_private_flag_is_not_overridden_by_caller(self):
        _, session, _ = self.fake_upstream()
        self.assertEqual(self.post(json={**self.payload, "public": True, "owner": "other"}).status_code, 200)
        note = json.loads(session.post.call_args.kwargs["data"]["json"])
        self.assertFalse(note["public"])
        self.assertNotIn("owner", note)

    def test_upstream_redirect_and_errors_are_not_followed_or_exposed(self):
        _, session, response = self.fake_upstream(body=b"synthetic-api-key upstream private HTML")
        for status in [301, 302, 400, 401, 403, 429, 500, 503]:
            with self.subTest(status=status):
                response.status_code = status
                actual = self.post()
                self.assertEqual(actual.status_code, 502)
                self.assertNotIn("synthetic-api-key", actual.get_data(as_text=True))
        self.assertEqual(session.post.call_count, 8)
        response.iter_content.assert_not_called()

    def test_http_200_error_invalid_json_and_wrong_shape_fail_closed(self):
        _, _, response = self.fake_upstream()
        for body in [b'{"error":"synthetic-api-key"}', b"<html>private upstream</html>", b"[]", b"null", b"\xff"]:
            with self.subTest(body=body):
                response.iter_content.return_value = [body]
                actual = self.post()
                self.assertEqual(actual.status_code, 502)
                self.assertNotIn("synthetic-api-key", actual.get_data(as_text=True))

    def test_timeout_is_bounded_and_never_retried(self):
        _, session, _ = self.fake_upstream()
        session.post.side_effect = requests.Timeout("synthetic-api-key in exception")
        response = self.post()
        self.assertEqual(response.status_code, 504)
        self.assertIn("unconfirmed", response.get_data(as_text=True))
        self.assertNotIn("synthetic-api-key", response.get_data(as_text=True))
        session.post.assert_called_once()

    def test_connection_failure_is_not_retried_or_exposed(self):
        _, session, _ = self.fake_upstream()
        session.post.side_effect = requests.ConnectionError("synthetic-api-key in exception")
        response = self.post()
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("synthetic-api-key", response.get_data(as_text=True))
        session.post.assert_called_once()

    def test_response_body_limit_closes_response(self):
        _, session, response = self.fake_upstream()
        response.iter_content.return_value = [b"a" * self.module.MAX_RESPONSE_BYTES, b"b"]
        self.assertEqual(self.post().status_code, 502)
        session.post.return_value.__exit__.assert_called_once()

    def test_request_body_limit_rejects_before_upstream(self):
        factory, _, _ = self.fake_upstream()
        with patch.dict(self.app.config, {"MAX_CONTENT_LENGTH": 32}):
            self.assertEqual(self.post().status_code, 413)
        factory.assert_not_called()

    def test_each_request_uses_a_fresh_session(self):
        factory, session, _ = self.fake_upstream()
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(factory.call_count, 2)
        self.assertEqual(session.post.call_count, 2)
        self.assertEqual(factory.return_value.__exit__.call_count, 2)

    def test_success_status_preserves_endpoint_contract(self):
        _, _, response = self.fake_upstream(status=201)
        self.assertEqual(self.post().status_code, 200 if WRAP_RESULT else 201)

    def test_python_entrypoint_runs_without_login_or_debug(self):
        with patch("requests.Session") as factory, patch("flask.Flask.run") as run, patch.dict(os.environ, {"PORT": "8123"}):
            runpy.run_path(str(APP_PATH), run_name="__main__")
        factory.assert_not_called()
        run.assert_called_once_with(host="0.0.0.0", port=8123, debug=False)


if __name__ == "__main__":
    unittest.main()
