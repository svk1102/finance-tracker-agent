# documents/urls.py
from django.urls import path
from documents import views

urlpatterns = [
    path("api/upload/", views.upload_pdf, name="upload_pdf"),
    path("api/upload/<str:job_id>/progress/", views.progress_stream, name="progress_stream"),
]