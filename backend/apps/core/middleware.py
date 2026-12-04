import logging

logger = logging.getLogger(__name__)


class AuditLogMiddleware:
    """
    Middleware to capture IP address for audit logging.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Attach real IP to request for use in audit logging
        request.real_ip = self._get_client_ip(request)
        response = self.get_response(request)
        return response

    def _get_client_ip(self, request):
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            return x_forwarded_for.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR")
