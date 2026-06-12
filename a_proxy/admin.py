from django.contrib import admin
from .models import DeepSeekToken, APIKey, ConversationSession

@admin.register(DeepSeekToken)
class DeepSeekTokenAdmin(admin.ModelAdmin):
    list_display = ('id', 'is_active', 'error_count', 'last_used_at', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('token_value',)

@admin.register(APIKey)
class APIKeyAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'key_prefix', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('user__email', 'name', 'key_prefix')

@admin.register(ConversationSession)
class ConversationSessionAdmin(admin.ModelAdmin):
    list_display = ('user', 'session_id', 'ds_chat_session_id', 'ds_token', 'created_at')
    search_fields = ('user__email', 'session_id', 'ds_chat_session_id')
