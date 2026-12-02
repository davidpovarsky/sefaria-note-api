"""Authenticated, bounded proxy for creating private Sefaria notes."""

import hmac
import json
import os

from flask import Flask, jsonify, request
import requests
from werkzeug.exceptions import RequestEntityTooLarge


NOTE_URL = "https://www.sefaria.org.il/api/notes/"
UPSTREAM_TIMEOUT = (5, 20)
MAX_RESPONSE_BYTES = 1024 * 1024
ENDPOINT = "/send_note"
SINGLE_REF = True
WRAP_RESULT = True


class UpstreamFailure(Exception):
    """An upstream error whose body must never be exposed to the caller."""


def create_note(api_key, text, refs):
    """Use Sefaria's supported JSON/form API; never retry a note mutation."""
    payload = {"text": text, "refs": refs, "type": "note", "public": False}
    with requests.Session() as session:
        with session.post(
            NOTE_URL,
            data={"apikey": api_key, "json": json.dumps(payload, ensure_ascii=False)},
            timeout=UPSTREAM_TIMEOUT,
            allow_redirects=False,
            stream=True,
        ) as response:
            if response.status_code not in (200, 201):
                raise UpstreamFailure()
            body = bytearray()
            for chunk in response.iter_content(chunk_size=8192):
                if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                    raise UpstreamFailure()
                body.extend(chunk)
            try:
                result = json.loads(body)
            except (ValueError, UnicodeDecodeError):
                raise UpstreamFailure() from None
            # Sefaria may report a rejected mutation as HTTP 200 + {"error": ...}.
            if not isinstance(result, dict) or "error" in result:
                raise UpstreamFailure()
            return result, response.status_code


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SEFARIA_API_KEY=os.environ.get("SEFARIA_API_KEY", ""),
        SEFARIA_PROXY_TOKEN=os.environ.get("SEFARIA_PROXY_TOKEN", ""),
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    if config is not None:
        app.config.update(config)

    @app.get("/")
    def health():
        return "Sefaria Note API is running!"

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(_error):
        return jsonify(error="Request body is too large"), 413

    @app.post(ENDPOINT)
    def submit_note():
        api_key = app.config.get("SEFARIA_API_KEY")
        expected = app.config.get("SEFARIA_PROXY_TOKEN")
        if not isinstance(api_key, str) or not api_key.strip() or not isinstance(expected, str) or not expected.strip():
            return jsonify(error="Service is not configured"), 503

        scheme, separator, supplied = request.headers.get("Authorization", "").partition(" ")
        if not separator or scheme.lower() != "bearer" or not hmac.compare_digest(
            supplied.encode("utf-8"), expected.encode("utf-8")
        ):
            return jsonify(error="Unauthorized"), 401

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Expected a JSON object"), 400
        text = data.get("text")
        refs = [data.get("ref")] if SINGLE_REF else data.get("refs")
        if not isinstance(text, str) or not text.strip() or not isinstance(refs, list) or not refs or any(
            not isinstance(ref, str) or not ref.strip() for ref in refs
        ):
            return jsonify(error="Provide nonempty text and a ref"), 400

        try:
            result, status = create_note(api_key, text, refs)
        except requests.Timeout:
            return jsonify(error="Sefaria request timed out; note creation is unconfirmed"), 504
        except (requests.RequestException, UpstreamFailure):
            return jsonify(error="Sefaria did not confirm note creation"), 502
        if WRAP_RESULT:
            return jsonify(success=True, result=result), 200
        return jsonify(result), status

    return app


# Importing the module creates no network session and performs no login.
app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
