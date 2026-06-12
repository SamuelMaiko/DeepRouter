from django.db import models
from django.conf import settings
from .DeepSeekToken import DeepSeekToken

class ConversationSession(models.Model):
    """
    Maps a user's custom session_id to the corresponding DeepSeek internal chat session and token.
    """
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='conversations')
    session_id = models.CharField(max_length=255, help_text="User's custom session ID.")
    ds_chat_session_id = models.CharField(max_length=255, help_text="DeepSeek's internal chat session ID.")
    parent_message_id = models.CharField(max_length=255, null=True, blank=True, help_text="The ID of the last response message for thread context.")
    ds_token = models.ForeignKey(DeepSeekToken, on_delete=models.SET_NULL, null=True, related_name='sessions', help_text="DeepSeek token associated with this session.")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'conversation_sessions'
        verbose_name = 'Conversation Session'
        verbose_name_plural = 'Conversation Sessions'
        unique_together = ('user', 'session_id')

    def __str__(self):
        return f"{self.user.email} - {self.session_id}"
