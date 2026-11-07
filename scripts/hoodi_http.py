"""Shared HTTP, local JWT test-token, and public-evidence redaction helpers."""
import base64
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request

from summarize_hoodi import scrub


def http(url, body=None, token=None, timeout=8):
    headers = {"User-Agent": "BAY-node-lab", "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(2_000_000).decode("utf-8", errors="replace")
            result = {"http_status": response.status, "body": raw}
    except urllib.error.HTTPError as exc:
        result = {"http_status": exc.code, "body": exc.read(3000).decode(errors="replace")}
    except Exception as exc:
        return {"error": str(exc)}
    try:
        result["json"] = json.loads(result["body"])
    except ValueError:
        pass
    return result


def jwt_token(key):
    def encode(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=")
    message = encode(b'{"alg":"HS256","typ":"JWT"}') + b"." + encode(json.dumps({"iat": int(time.time())}, separators=(",", ":")).encode())
    return (message + b"." + encode(hmac.new(key, message, hashlib.sha256).digest())).decode()


def clean(value):
    value = scrub(value)
    if isinstance(value, dict):
        return {key: "[redacted]" if key in {"peer_id", "enr", "p2p_addresses", "discovery_addresses"}
                else clean(item) for key, item in value.items()}
    if isinstance(value, list):
        return [clean(item) for item in value]
    return value
