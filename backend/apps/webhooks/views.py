"""
Webhook receivers for GitHub, Vercel, Netlify, and Render.

Security rules:
1. Validate webhook signature before any processing.
2. Never perform heavy work inside the webhook request.
3. Queue Celery tasks for all processing.
4. Record every received webhook event.
"""

import hashlib
import hmac
import json
import logging

from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework import status

from apps.sync.models import WebhookEvent

logger = logging.getLogger(__name__)


def _verify_github_signature(payload_body: bytes, signature_header: str) -> bool:
    """Verify GitHub webhook HMAC-SHA256 signature."""
    secret = settings.GITHUB_WEBHOOK_SECRET
    if not secret:
        logger.warning("GitHub webhook secret not configured — skipping signature validation")
        return True  # Allow in dev when secret not set

    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected_sig = "sha256=" + hmac.new(
        secret.encode(),
        payload_body,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected_sig, signature_header)


def _verify_vercel_signature(payload_body: bytes, signature_header: str) -> bool:
    """Verify Vercel webhook signature."""
    secret = settings.VERCEL_WEBHOOK_SECRET
    if not secret:
        return True

    if not signature_header:
        return False

    expected = hmac.new(secret.encode(), payload_body, hashlib.sha1).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def _verify_netlify_signature(payload_body: bytes, signature_header: str) -> bool:
    """Verify Netlify webhook signature."""
    secret = settings.NETLIFY_WEBHOOK_SECRET
    if not secret:
        return True

    if not signature_header:
        return False

    expected = hmac.new(secret.encode(), payload_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


@method_decorator(csrf_exempt, name="dispatch")
class GitHubWebhookView(APIView):
    """Receive GitHub webhook events."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        payload_body = request.body
        signature = request.headers.get("X-Hub-Signature-256", "")
        event_type = request.headers.get("X-GitHub-Event", "unknown")

        signature_valid = _verify_github_signature(payload_body, signature)

        try:
            payload = json.loads(payload_body)
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON"}, status=status.HTTP_400_BAD_REQUEST)

        # Record the event regardless of signature status
        webhook_event = WebhookEvent.objects.create(
            provider="github",
            event_type=event_type,
            payload=payload,
            signature_valid=signature_valid,
            raw_headers={
                "X-GitHub-Event": event_type,
                "X-GitHub-Delivery": request.headers.get("X-GitHub-Delivery", ""),
            },
        )

        if not signature_valid:
            logger.warning(f"GitHub webhook: invalid signature for event {event_type}")
            return Response({"error": "Invalid signature"}, status=status.HTTP_401_UNAUTHORIZED)

        # Queue processing task
        from apps.sync.tasks import process_github_webhook
        process_github_webhook.delay(str(webhook_event.id))

        return Response({"received": True})


@method_decorator(csrf_exempt, name="dispatch")
class VercelWebhookView(APIView):
    """Receive Vercel webhook events."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        payload_body = request.body
        signature = request.headers.get("x-vercel-signature", "")

        try:
            payload = json.loads(payload_body)
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON"}, status=status.HTTP_400_BAD_REQUEST)

        event_type = payload.get("type", "unknown")
        signature_valid = _verify_vercel_signature(payload_body, signature)

        WebhookEvent.objects.create(
            provider="vercel",
            event_type=event_type,
            payload=payload,
            signature_valid=signature_valid,
        )

        if not signature_valid:
            return Response({"error": "Invalid signature"}, status=status.HTTP_401_UNAUTHORIZED)

        # Queue targeted sync for the affected project
        project_id = payload.get("payload", {}).get("projectId")
        if project_id:
            from apps.sync.tasks import sync_single_provider
            sync_single_provider.delay("vercel")

        return Response({"received": True})


@method_decorator(csrf_exempt, name="dispatch")
class NetlifyWebhookView(APIView):
    """Receive Netlify webhook events."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        payload_body = request.body
        signature = request.headers.get("X-Webhook-Signature", "")

        try:
            payload = json.loads(payload_body)
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON"}, status=status.HTTP_400_BAD_REQUEST)

        event_type = request.headers.get("X-Netlify-Event", payload.get("event", "unknown"))
        signature_valid = _verify_netlify_signature(payload_body, signature)

        WebhookEvent.objects.create(
            provider="netlify",
            event_type=event_type,
            payload=payload,
            signature_valid=signature_valid,
        )

        if not signature_valid:
            return Response({"error": "Invalid signature"}, status=status.HTTP_401_UNAUTHORIZED)

        from apps.sync.tasks import sync_single_provider
        sync_single_provider.delay("netlify")

        return Response({"received": True})


@method_decorator(csrf_exempt, name="dispatch")
class RenderWebhookView(APIView):
    """Receive Render webhook events."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        payload_body = request.body

        try:
            payload = json.loads(payload_body)
        except json.JSONDecodeError:
            return Response({"error": "Invalid JSON"}, status=status.HTTP_400_BAD_REQUEST)

        event_type = payload.get("type", "unknown")

        # Render doesn't currently use a signature header — accept and queue
        WebhookEvent.objects.create(
            provider="render",
            event_type=event_type,
            payload=payload,
            signature_valid=True,
        )

        from apps.sync.tasks import sync_single_provider
        sync_single_provider.delay("render")

        return Response({"received": True})
