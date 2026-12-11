"""业务逻辑层：Provider 地址安全校验（SSRF 防护）。"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.core.errors import ValidationError

_PRIVATE_NETWORKS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "0.0.0.0/8",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
    )
)


def is_blocked_ip(ip: str) -> bool:
    """判断 IP 是否落在内网/回环/元数据地址段。"""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return any(address in network for network in _PRIVATE_NETWORKS)


def ssrf_check(base_url: str) -> None:
    """仅允许公网 HTTPS；DNS 解析后逐 IP 校验，覆盖内网/回环/元数据地址。

    空地址直接放行（对应 Mock Provider 演示模式）。
    """
    if not base_url:
        return
    parsed = urlparse(base_url)
    if parsed.scheme != "https":
        raise ValidationError("base_url 仅允许 HTTPS")
    host = (parsed.hostname or "").lower()
    if not host:
        raise ValidationError("base_url 缺少主机名")
    try:
        ipaddress.ip_address(host)
        if is_blocked_ip(host):
            raise ValidationError("base_url 指向内网、回环或元数据地址，已拒绝")
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError as exc:
        raise ValidationError("base_url 域名解析失败") from exc
    for info in infos:
        if is_blocked_ip(str(info[4][0])):
            raise ValidationError("base_url 解析到内网地址，已拒绝")
