import logging
import socket
import threading
import time
from typing import Any, Dict, Optional
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import PyMongoError

from backend.config import get_settings

logger = logging.getLogger(__name__)

_client_lock = threading.Lock()
_client: Optional[MongoClient] = None
_db: Optional[Database] = None
_indexes_ensured: bool = False


def get_client() -> MongoClient:
    """Return a thread-safe singleton MongoClient (MongoDB Atlas or mongomock in test mode)."""
    global _client
    if _client is not None:
        return _client

    with _client_lock:
        if _client is not None:
            return _client

        settings = get_settings()
        if settings.USE_MOCK_DB:
            import mongomock

            logger.info("Initializing mongomock database client (USE_MOCK_DB=true).")
            _client = mongomock.MongoClient()
        else:
            logger.info("Connecting to MongoDB Atlas database '%s'.", settings.MONGODB_DB_NAME)
            client_kwargs: Dict[str, Any] = {
                "serverSelectionTimeoutMS": 5000,
                "connectTimeoutMS": 5000,
                "socketTimeoutMS": 15000,
                "heartbeatFrequencyMS": 10000,
                "maxPoolSize": 50,
                "minPoolSize": 1,
                "maxIdleTimeMS": 60000,
                "waitQueueTimeoutMS": 5000,
                "retryWrites": True,
                "retryReads": True,
            }
            if settings.MONGODB_URI.startswith("mongodb+srv://"):
                try:
                    import certifi

                    client_kwargs["tlsCAFile"] = certifi.where()
                except ImportError:
                    logger.warning("certifi not installed; falling back to system CA store.")
            _client = MongoClient(settings.MONGODB_URI, **client_kwargs)
    return _client


def get_db() -> Database:
    """Return the configured MongoDB database instance."""
    global _db
    if _db is not None:
        return _db
    settings = get_settings()
    _db = get_client()[settings.MONGODB_DB_NAME]
    return _db


def get_collection(name: str) -> Collection:
    """Return a named collection from the configured database."""
    return get_db()[name]


def mark_indexes_ensured(value: bool = True) -> None:
    global _indexes_ensured
    _indexes_ensured = value


def ensure_indexes_if_needed() -> None:
    """Lazily ensure MongoDB indexes once connectivity succeeds."""
    global _indexes_ensured
    if _indexes_ensured:
        return
    from backend.database.indexes import ensure_indexes

    ensure_indexes()
    _indexes_ensured = True


def ping_db(retries: int = 3, base_delay: float = 0.4) -> bool:
    """Verify MongoDB connectivity with bounded exponential backoff on transient failures."""
    attempts = max(1, int(retries))
    for attempt in range(attempts):
        try:
            get_client().admin.command("ping")
            return True
        except PyMongoError as exc:
            err_type = type(exc).__name__
            logger.warning(
                "MongoDB ping attempt %d/%d failed (%s).",
                attempt + 1,
                attempts,
                err_type,
            )
            if attempt < attempts - 1:
                time.sleep(base_delay * (2 ** attempt))
        except Exception as exc:
            logger.warning("Unexpected error during MongoDB ping (%s).", type(exc).__name__)
            return False
    return False


def _detect_address_family(client: MongoClient, use_mock: bool) -> str:
    """Safely report the active socket address family without exposing IPs or credentials."""
    if use_mock:
        return "in-memory"
    try:
        addr = getattr(client, "address", None)
        if not addr:
            return "unknown"
        host, port = addr[0], int(addr[1])
        # Check which address family PyMongo's active server description or socket resolves cleanly
        for fam, label in ((socket.AF_INET6, "IPv6"), (socket.AF_INET, "IPv4")):
            try:
                infos = socket.getaddrinfo(host, port, fam, socket.SOCK_STREAM)
                if infos:
                    with socket.socket(fam, socket.SOCK_STREAM) as s:
                        s.settimeout(1.5)
                        s.connect(infos[0][4])
                        return label
            except OSError:
                continue
    except Exception:
        pass
    return "unknown"


def get_db_health(retries: int = 2, base_delay: float = 0.25) -> Dict[str, Any]:
    """Return structured, credential-free database health status with transient retry."""
    settings = get_settings()
    attempts = max(1, int(retries))
    last_err: Optional[str] = None
    t0 = time.perf_counter()

    for attempt in range(attempts):
        try:
            client = get_client()
            client.admin.command("ping")
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            ensure_indexes_if_needed()
            addr_family = _detect_address_family(client, settings.USE_MOCK_DB)
            logger.info(
                "MongoDB health check OK (mode=%s, address_family=%s, latency_ms=%.2f).",
                "mock" if settings.USE_MOCK_DB else "atlas",
                addr_family,
                latency_ms,
            )
            return {
                "connected": True,
                "mode": "mock" if settings.USE_MOCK_DB else "atlas",
                "address_family": addr_family,
                "latency_ms": latency_ms,
                "error_type": None,
            }
        except PyMongoError as exc:
            last_err = type(exc).__name__
            logger.warning(
                "MongoDB health check attempt %d/%d failed (%s).",
                attempt + 1,
                attempts,
                last_err,
            )
            if attempt < attempts - 1:
                time.sleep(base_delay * (2 ** attempt))
        except Exception as exc:
            last_err = type(exc).__name__
            logger.warning("Unexpected MongoDB health check error (%s).", last_err)
            break

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "connected": False,
        "mode": "mock" if settings.USE_MOCK_DB else "atlas",
        "address_family": "unknown",
        "latency_ms": latency_ms,
        "error_type": last_err,
    }


def close_db() -> None:
    """Close the MongoDB client connection."""
    global _client, _db, _indexes_ensured
    with _client_lock:
        if _client is not None:
            _client.close()
            _client = None
            _db = None
            _indexes_ensured = False


def reset_db_for_tests() -> None:
    """Reset cached client/db instances (used in pytest fixtures)."""
    close_db()
