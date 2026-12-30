from django.urls import path

from . import views

urlpatterns = [
    path("words", views.WordListView.as_view()),
    path("words/<int:pk>", views.WordDetailView.as_view()),
    path("words/<int:pk>/photo", views.WordPhotoView.as_view()),
    path("words/<int:pk>/review", views.ReviewView.as_view()),
    path("words/<int:pk>/practices", views.PracticeView.as_view()),
    path("reviews", views.ReviewListView.as_view()),
    path("progress", views.ProgressView.as_view()),
]
