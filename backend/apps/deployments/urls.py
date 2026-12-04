from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import DeploymentViewSet, ProviderAccountViewSet, ProviderCredentialViewSet

router = DefaultRouter()
router.register(r"accounts", ProviderAccountViewSet, basename="provider-account")
router.register(r"credentials", ProviderCredentialViewSet, basename="provider-credential")
router.register(r"", DeploymentViewSet, basename="deployment")

urlpatterns = [
    path("", include(router.urls)),
]
