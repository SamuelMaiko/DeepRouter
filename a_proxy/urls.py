from django.urls import path
from .views import ChatCompletionsView, APIKeyView, DashboardView

urlpatterns = [
    path('v1/chat/completions', ChatCompletionsView.as_view(), name='chat_completions'),
    path('api/keys/', APIKeyView.as_view(), name='api_keys'),
    path('dashboard/', DashboardView.as_view(), name='dashboard'),
]

