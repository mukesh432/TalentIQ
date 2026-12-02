"""Safe standalone MongoDB Atlas connectivity diagnostic (never prints credentials or weakens TLS)."""

import socket
import ssl
import sys
from urllib.parse import urlparse

import certifi
import dns.resolver
import pymongo

from backend.config import get_settings
from backend.database.connection import close_db, ping_db


def run_diagnostic() -> int:
    settings = get_settings()
    print(f"Python: {sys.version.split()[0]} | PyMongo: {pymongo.__version__} | OpenSSL: {ssl.OPENSSL_VERSION}")
    print(f"USE_MOCK_DB: {settings.USE_MOCK_DB} | DB Name: {settings.MONGODB_DB_NAME}")
    print(f"CA Bundle (certifi): {certifi.where()}")

    if settings.USE_MOCK_DB:
        ok = ping_db()
        print(f"Mock DB ping: {ok}")
        close_db()
        return 0 if ok else 1

    parsed = urlparse(settings.MONGODB_URI)
    print(f"URI scheme: {parsed.scheme} | Cluster host: {parsed.hostname}")

    hosts = []
    if parsed.scheme == "mongodb+srv" and parsed.hostname:
        try:
            srvs = dns.resolver.resolve(f"_mongodb._tcp.{parsed.hostname}", "SRV")
            hosts = [str(r.target).rstrip(".") for r in srvs]
            print(f"DNS SRV resolved {len(hosts)} shard host(s).")
        except Exception as exc:
            print(f"DNS SRV lookup failed ({type(exc).__name__}).")
    elif parsed.hostname:
        hosts = [parsed.hostname]

    if hosts:
        h = hosts[0]
        ctx = ssl.create_default_context(cafile=certifi.where())
        for fam, label in ((socket.AF_INET, "IPv4 (AF_INET)"), (socket.AF_INET6, "IPv6 (AF_INET6)")):
            try:
                infos = socket.getaddrinfo(h, 27017, fam, socket.SOCK_STREAM)
                if not infos:
                    print(f"TLS {label} on {h}:27017 -> No DNS address")
                    continue
                with socket.socket(fam, socket.SOCK_STREAM) as sock:
                    sock.settimeout(5)
                    sock.connect(infos[0][4])
                    with ctx.wrap_socket(sock, server_hostname=h) as ssock:
                        print(f"TLS {label} OK: {ssock.version()} ({ssock.cipher()[0]})")
            except Exception as exc:
                print(f"TLS {label} FAILED on {h}:27017 -> {type(exc).__name__}")

    ok = ping_db()
    close_db()
    print(f"MongoDB ping_db(): {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(run_diagnostic())
