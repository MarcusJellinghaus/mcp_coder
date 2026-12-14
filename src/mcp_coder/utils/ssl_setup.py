"""Truststore support for OS certificate store integration.

Activates truststore to use the OS certificate store, fixing SSL errors
behind corporate proxies where Python's bundled certifi certificates are
not sufficient.
"""

import logging

import truststore

logger = logging.getLogger(__name__)

_injected: bool = False


def ensure_truststore() -> None:
    """Activate truststore for OS certificate store integration.

    Idempotent — calls truststore.inject_into_ssl() at most once.
    """
    global _injected  # noqa: PLW0603  # module-level state, reset by tests
    if _injected:
        return
    truststore.inject_into_ssl()
    _injected = True
    logger.debug("truststore activated: using OS certificate store")
