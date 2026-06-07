from django.db import models
from pgvector.django import VectorField

class QueryCache(models.Model):
    question           = models.TextField()
    question_embedding = VectorField(dimensions=768)
    response           = models.JSONField()
    hit_count          = models.IntegerField(default=0)
    created_at         = models.DateTimeField(auto_now_add=True)
    last_hit_at        = models.DateTimeField(null=True, blank=True)
    entities           = models.CharField(max_length=500, default="", blank=True)

    class Meta:
        db_table = "query_cache"

    def __str__(self):
        return f"QueryCache({self.question[:60]})"