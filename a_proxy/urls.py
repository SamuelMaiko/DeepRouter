from django.urls import path
from .views import ChatCompletionsView, APIKeyView

urlpatterns = [
    path('v1/chat/completions', ChatCompletionsView.as_view(), name='chat_completions'),
    path('api/keys/', APIKeyView.as_view(), name='api_keys'),
]

