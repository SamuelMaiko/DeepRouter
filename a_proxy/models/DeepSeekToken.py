from django.db import models

class DeepSeekToken(models.Model):
    """
    Represents a DeepSeek web account token in the rotation pool.
    """
    token_value = models.TextField(help_text="The authorization token (localStorage token) from chat.deepseek.com")
    is_active = models.BooleanField(default=True, help_text="Designates whether this token is active and should be used.")
    error_count = models.IntegerField(default=0, help_text="Number of consecutive request failures. Tokens with high failures can be auto-disabled.")
    last_used_at = models.DateTimeField(null=True, blank=True, help_text="Timestamp of when this token was last used to balance load.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'deepseek_tokens'
        verbose_name = 'DeepSeek Token'
        verbose_name_plural = 'DeepSeek Tokens'
        ordering = ['last_used_at']

    def __str__(self):
        return f"Token #{self.id} (Active: {self.is_active})"
