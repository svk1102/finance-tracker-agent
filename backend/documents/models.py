from django.db import models
from pgvector.django import VectorField

class Transaction(models.Model):
    date = models.DateField()
    description = models.TextField()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    type = models.CharField(max_length=10)  # debit / credit
    source_file = models.CharField(max_length=255)  # just the filename string
    embedding = VectorField(dimensions=768, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.date} | {self.description[:50]} | {self.amount}"

    class Meta:
        indexes = [
            models.Index(fields=['date']),
            models.Index(fields=['type']),
        ]

