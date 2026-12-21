"""DRF throttle classes that respect the trusted proxy configuration.

DRF's built-in throttles key on ``REMOTE_ADDR``, which is the proxy's address
when the Next.js frontend forwards the request. These classes reuse
``apps.accounts.utils.client_ip`` so a single rule decides what "the client" is.
"""

from __future__ import annotations

from rest_framework.throttling import AnonRateThrottle, ScopedRateThrottle

from apps.accounts.utils import client_ip


class TrustedProxyMixin:
    def get_ident(self, request):
        return client_ip(request) or super().get_ident(request)  # type: ignore[misc]


class TrustedProxyScopedRateThrottle(TrustedProxyMixin, ScopedRateThrottle):
    """Scope-based throttle (``throttle_scope = "public_read"``)."""


class TrustedProxyAnonRateThrottle(TrustedProxyMixin, AnonRateThrottle):
    """Anonymous throttle keyed on the resolved client IP."""
