"""密码哈希与登录令牌。

为了少装依赖，这里用标准库实现 PBKDF2 密码哈希和 HS256 签名的 JWT 风格令牌，
格式与 JWT 一致（header.payload.signature，base64url 无填充）。
"""

import base64
import hashlib
import hmac
import json
import os
import time

from .config import get_settings

_ITERATIONS = 210_000


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _sign(message: str) -> str:
    secret = get_settings().secret_key.encode("utf-8")
    return _b64encode(hmac.new(secret, message.encode("ascii"), hashlib.sha256).digest())


def create_token(user_id: int, role: str) -> str:
    settings = get_settings()
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(time.time()),
        "exp": int(time.time()) + settings.token_ttl_hours * 3600,
    }
    head = _b64encode(json.dumps(header, separators=(",", ":")).encode())
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    return f"{head}.{body}.{_sign(f'{head}.{body}')}"


def decode_token(token: str) -> dict | None:
    try:
        head, body, signature = token.split(".")
    except ValueError:
        return None
    if not hmac.compare_digest(_sign(f"{head}.{body}"), signature):
        return None
    try:
        payload = json.loads(_b64decode(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload
