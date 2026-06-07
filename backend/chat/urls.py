# documents/urls.py
from django.urls import path
from chat import views

urlpatterns = [
    path("api/chat/", views.chat, name="chat"),
]