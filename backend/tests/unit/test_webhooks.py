"""
Tests for webhook signature verification.
"""

import hashlib
import hmac
import json
import pytest
from unittest.mock import patch, MagicMock


class TestGitHubWebhookSignature:
    def _compute_signature(self, secret: str, body: bytes) -> str:
        return "sha256=" + hmac.new(
            secret.encode(), body, hashlib.sha256
        ).hexdigest()

    def test_valid_signature_accepted(self):
        from apps.webhooks.views import _verify_github_signature

        secret = "test-webhook-secret"
        body = b'{"action": "push"}'
        sig = self._compute_signature(secret, body)

        with patch("apps.webhooks.views.settings") as mock_settings:
            mock_settings.GITHUB_WEBHOOK_SECRET = secret
            result = _verify_github_signature(body, sig)

        assert result is True

    def test_invalid_signature_rejected(self):
        from apps.webhooks.views import _verify_github_signature

        secret = "test-webhook-secret"
        body = b'{"action": "push"}'
        bad_sig = "sha256=0000000000000000000000000000000000000000000000000000000000000000"

        with patch("apps.webhooks.views.settings") as mock_settings:
            mock_settings.GITHUB_WEBHOOK_SECRET = secret
            result = _verify_github_signature(body, bad_sig)

        assert result is False

    def test_missing_signature_rejected(self):
        from apps.webhooks.views import _verify_github_signature

        with patch("apps.webhooks.views.settings") as mock_settings:
            mock_settings.GITHUB_WEBHOOK_SECRET = "test-secret"
            result = _verify_github_signature(b"body", "")

        assert result is False

    def test_no_secret_configured_allows_through(self):
        from apps.webhooks.views import _verify_github_signature

        with patch("apps.webhooks.views.settings") as mock_settings:
            mock_settings.GITHUB_WEBHOOK_SECRET = ""
            result = _verify_github_signature(b"body", "sha256=anything")

        assert result is True  # Dev mode: no secret = skip validation
