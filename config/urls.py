from django.urls import include, path

urlpatterns = [
    path("", include("wallet_api.urls")),
]
