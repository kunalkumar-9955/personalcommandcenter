from django.urls import path
from .views import (
    GitHubWebhookView,
    VercelWebhookView,
    NetlifyWebhookView,
    RenderWebhookView,
)

urlpatterns = [
    path("github/", GitHubWebhookView.as_view(), name="webhook-github"),
    path("vercel/", VercelWebhookView.as_view(), name="webhook-vercel"),
    path("netlify/", NetlifyWebhookView.as_view(), name="webhook-netlify"),
    path("render/", RenderWebhookView.as_view(), name="webhook-render"),
]
