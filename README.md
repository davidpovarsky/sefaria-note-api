# sefaria-note-api

A small authenticated service for creating private Sefaria notes.

## Configuration and compatibility

Set `SEFARIA_API_KEY` to an API key authorized by Sefaria for the intended account. Set `SEFARIA_PROXY_TOKEN` to a separate high-entropy secret used by this service's callers. Supply secrets through the hosting platform's secret/environment settings; do not commit them. Requests fail closed with 503 until both values exist.

Call `POST /send_note` with `Authorization: Bearer <proxy token>`, `Content-Type: application/json`, and a JSON object containing `text` and `ref` (one nonempty string). Notes are always private. Success retains the existing `success: true` and `result` envelope with status 200.

This branch changes the authentication/configuration contract. Existing callers must add the bearer header, and deployments must supply the two separate secrets before integration. The previous source contained account credentials; credential rotation and assessment of historical exposure remain an owner follow-up. This patch neither logs into that account nor rewrites repository history. No production deployment is part of this change.

## Upstream behavior

The service posts to the existing `https://www.sefaria.org.il/api/notes/` endpoint, using form fields `apikey` and `json`. The latter is actual JSON, preserving Hebrew, quotes, newlines and JSON booleans. This contract was checked against Sefaria's `reader/views.py`, function `notes_api`, observed blob `becdbb39e647972dec14489ff6bccca1a97bd710` on 2026-12-02. [Observed upstream source blob](https://api.github.com/repos/Sefaria/Sefaria-Project/git/blobs/becdbb39e647972dec14489ff6bccca1a97bd710). The observed source does not establish the currently deployed server version or a particular API key's permissions.

Importing the application performs no network calls. Each note request uses a separate short-lived session, connect/read timeouts of 5/20 seconds, no redirects and no automatic retries. Request and decoded response bodies are limited to 1 MiB. Non-success HTTP statuses, malformed JSON and JSON error responses fail with a generic 502; timeouts use 504 and state that creation is unconfirmed. Raw upstream errors and exception details are not returned. These request timeouts bound connection and socket inactivity; they are not a whole-request wall-clock deadline. A timeout may occur after Sefaria saved the note, so check the account before manually retrying.

`GET /` is a public liveness response, not proof that credentials or the upstream connection work. `python app.py` starts Flask on `0.0.0.0`, `PORT` (default 5000), with debug disabled. Existing launch manifests are retained; production WSGI hosting remains a separate deployment concern.

## Offline verification

Install the existing `requirements.txt` in an isolated environment, then run:

```sh
python -m unittest discover -s tests -v
bash scripts/validate-project-board.sh
```

The suite uses Flask's test client and mocked upstream sessions with synthetic values. Socket connections are denied. It checks import/startup, configuration, authentication, input validation, JSON fidelity, private notes, bounded errors, response cleanup and endpoint compatibility. These tests do not log in, create a live note, prove production configuration, or prove the Python 3.11 Docker runtime.
