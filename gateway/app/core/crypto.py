"""加密与脱敏工具：AES-256-GCM、VK sha256、Key 掩码、Prompt 脱敏。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings

_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_ID_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_CARD_RE = re.compile(r"(?<!\d)\d{16,19}(?!\d)")
_KEY_RE = re.compile(r"sk-[A-Za-z0-9_-]{12,}")


def _master_keys(settings: Settings) -> list[bytes]:
    keys = [base64.b64decode(settings.master_key_b64, validate=True)]
    if settings.master_key_previous_b64:
        keys.append(base64.b64decode(settings.master_key_previous_b64, validate=True))
    return keys


def encrypt_secret(plain: str, settings: Settings, *, key_version: int = 1) -> tuple[bytes, bytes, bytes, int]:
    """返回 (ciphertext, iv, tag, key_version)，主密钥不入库。"""
    keys = _master_keys(settings)
    index = key_version - 1 if 1 <= key_version <= len(keys) else 0
    key = keys[index]
    iv = os.urandom(12)
    aes = AESGCM(key)
    combined = aes.encrypt(iv, plain.encode("utf-8"), b"lm-gateway")
    return combined[:-16], iv, combined[-16:], index + 1


def decrypt_secret(ciphertext: bytes, iv: bytes, tag: bytes, settings: Settings, key_version: int = 1) -> str:
    """支持主密钥双版本解密；解密失败不进入异常栈的明文。"""
    keys = _master_keys(settings)
    if key_version > len(keys) or key_version < 1:
        raise ValueError("key_version invalid")
    key = keys[key_version - 1]
    try:
        raw = AESGCM(key).decrypt(iv, ciphertext + tag, b"lm-gateway")
    except Exception as exc:
        raise ValueError("secret decrypt failed") from exc
    return raw.decode("utf-8")


def hash_virtual_key(plain: str, settings: Settings) -> str:
    """VK 使用带盐 sha256（不是 bcrypt / argon2，便于前缀索引比对）。"""
    digest = hashlib.sha256()
    digest.update(settings.vk_hash_salt.encode("utf-8"))
    digest.update(b":")
    digest.update(plain.encode("utf-8"))
    return digest.hexdigest()


def generate_virtual_key() -> tuple[str, str, str]:
    """返回 (明文, 8 位前缀, sha256 哈希需要调用方使用 hash_virtual_key)。"""
    secret = os.urandom(16).hex()
    plain = f"sk-lm-{secret}"
    # 文档约定：sk-lm- + 8 位前缀（索引用）+ 32 位随机
    return plain, plain[:14], secret


def mask_key(value: str) -> str:
    """日志中的 Key 一律只显示前 8 位 + ****。"""
    if not value:
        return ""
    return value[:8] + "****"


def redact_text(text: str) -> str:
    """Prompt/Completion 默认脱敏摘要，屏蔽手机号/身份证/邮箱/银行卡/密钥。"""
    result = _KEY_RE.sub("sk-****", text)
    result = _EMAIL_RE.sub("***@***", result)
    result = _ID_RE.sub("******************", result)
    result = _CARD_RE.sub("****************", result)
    result = _PHONE_RE.sub("***********", result)
    return result


def digest_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def safe_equal(left: str, right: str) -> bool:
    return hmac.compare_digest(left, right)
