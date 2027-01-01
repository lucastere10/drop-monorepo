from __future__ import annotations

from ipaddress import ip_address, ip_network


def client_ip(request) -> str | None:
    """The address of the visitor, which the site passes on (apps/web/lib/api.ts).

    Who calls the API directly can write any address here. So this is only good for a limit that
    keeps the use fair, never to allow something or to hold the costs.
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR") or ""
    for value in (forwarded.split(",")[0], request.META.get("REMOTE_ADDR") or ""):
        try:
            ip = ip_address(value.strip())
        except ValueError:
            continue
        # Node writes 203.0.113.7 as ::ffff:203.0.113.7.
        return str(getattr(ip, "ipv4_mapped", None) or ip)
    return None


def visitor_key(request) -> str:
    """One per home or office: with IPv6, each of them has billions of addresses."""
    ip = client_ip(request)
    if ip and ":" in ip:
        return str(ip_network(f"{ip}/64", strict=False).network_address)
    return ip or "unknown"
