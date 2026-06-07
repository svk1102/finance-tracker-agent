# finance_agent/celery.py
import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "finance_agent.settings")

app = Celery("finance_agent")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()