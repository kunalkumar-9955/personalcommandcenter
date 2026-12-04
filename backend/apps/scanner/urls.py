from django.urls import path
from .views import ScannerConfigView, ScanTriggerView, DefaultLocationsView

urlpatterns = [
    path("config/", ScannerConfigView.as_view(), name="scanner-config"),
    path("scan/", ScanTriggerView.as_view(), name="scanner-trigger"),
    path("defaults/", DefaultLocationsView.as_view(), name="scanner-defaults"),
]
