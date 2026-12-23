"""Restricted SSH command. Only allow desktop operations on the loopback API."""
import http.client
import json
import re
import sys
from urllib.parse import urlencode
from pathlib import Path

token = Path("/etc/traffic-api/token").read_text().strip()


def forward(message):
    method, path = message["method"], message["path"]
    if method == "GET":
        if path not in ("/snapshot", "/auth/me", "/health", "/users", "/logs"):
            raise ValueError
        if path == "/logs":
            params = message.get("body") or {}
            path += "?" + urlencode({k: params[k] for k in ("action","keyword","page") if k in params})
    elif method == "POST" and path in ("/auth/register", "/auth/login", "/auth/logout", "/auth/refresh"):
        pass
    elif method == "PUT" and (path in ("/auth/me", "/auth/password") or re.fullmatch("/users/[0-9]+", path)):
        pass
    elif method in ("POST", "PUT", "DELETE"):
        suffix = "" if method == "POST" else "/[0-9]+"
        if not re.fullmatch("/equipment(?:/[0-9]+/maintenance)?" + suffix, path):
            raise ValueError
    else:
        raise ValueError
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    if message.get("session"):
        headers["X-Session"] = message["session"]
    if path == "/snapshot" and message.get("version") is not None:
        headers["X-Revision"] = str(int(message["version"]))
    if path.startswith("/equipment") and method in ("PUT", "DELETE"):
        headers["If-Match"] = str(int(message["version"]))
    conn = http.client.HTTPConnection("127.0.0.1", 8416, timeout=7)
    try:
        conn.request(method, path, json.dumps(message.get("body")), headers)
        response = conn.getresponse()
        return {"status": response.status, "data": json.loads(response.read())}
    finally:
        conn.close()


while line := sys.stdin.buffer.readline(1048577):
    if len(line) > 1048576:
        break
    try:
        reply = forward(json.loads(line))
    except (KeyError, TypeError, ValueError, OSError, http.client.HTTPException):
        reply = {"status": 502, "data": {"detail": "接口请求失败，请刷新核对数据。"}}
    print(json.dumps(reply), flush=True)
