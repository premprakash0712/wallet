from django.urls import path

from . import views

urlpatterns = [
    path("accounts", views.create_account),
    path("accounts/<int:account_id>", views.get_account),
    path("accounts/<int:account_id>/deposit", views.deposit),
    path("transfers", views.transfer),
]
