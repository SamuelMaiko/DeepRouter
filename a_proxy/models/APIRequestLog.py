from django.db import models
from django.conf import settings
from .APIKey import APIKey

class APIRequestLog(models.Model):
    """
    Logs API requests routed through DeepRouter, storing latency, tokens, status codes, and models.
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="api_request_logs",
        help_text="User who made the request."
    )
    api_key = models.ForeignKey(
        APIKey,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="request_logs",
        help_text="API key used to authenticate the request."
    )
    endpoint = models.CharField(
        max_length=255,
        default="/v1/chat/completions",
        help_text="The API endpoint called."
    )
    status_code = models.IntegerField(help_text="HTTP status code returned.")
    latency = models.IntegerField(help_text="Latency of the request in milliseconds.")
    model = models.CharField(
        max_length=100,
        default="deepseek-chat",
        help_text="The model specified in the request."
    )
    prompt_tokens = models.IntegerField(default=0, help_text="Number of prompt tokens.")
    completion_tokens = models.IntegerField(default=0, help_text="Number of completion tokens.")
    total_tokens = models.IntegerField(default=0, help_text="Total tokens consumed.")
    timestamp = models.DateTimeField(auto_now_add=True, help_text="Time when the request was made.")

    class Meta:
        db_table = "api_request_logs"
        verbose_name = "API Request Log"
        verbose_name_plural = "API Request Logs"
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.user.email} - {self.endpoint} - {self.status_code} ({self.latency}ms)"
