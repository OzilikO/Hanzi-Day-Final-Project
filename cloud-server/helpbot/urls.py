from django.urls import path

from . import views

urlpatterns = [path("help", views.HelpView.as_view())]
