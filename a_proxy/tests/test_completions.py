import pytest
from unittest.mock import patch, MagicMock
from django.urls import reverse
from django.utils import timezone
from a_dashboard.models import CustomUser
from a_proxy.models import APIKey, DeepSeekToken

@pytest.mark.django_db
class TestChatCompletionsView:
    @pytest.fixture(autouse=True)
    def setup_method(self):
        """Create a user, active API key, and DeepSeek token seed."""
        self.user = CustomUser.objects.create_user(
            email='developer@example.com',
            username='developer',
            password='password123'
        )
        
        # Generate and save a valid API key
        self.raw_key = APIKey.generate_key_string()
        self.key_hash = APIKey.hash_key(self.raw_key)
        self.api_key = APIKey.objects.create(
            user=self.user,
            name='Test Key',
            key_prefix=self.raw_key[:12],
            key_hash=self.key_hash,
            is_active=True
        )

        # Register a mock DeepSeek upstream token in pool
        self.ds_token = DeepSeekToken.objects.create(
            token_value='mock-token-value-xyz',
            is_active=True,
            last_used_at=timezone.now()
        )

        self.url = reverse('chat_completions')

    def test_missing_api_key(self, client):
        """Request fails with 401 if authorization header is missing."""
        response = client.post(self.url, {}, content_type='application/json')
        assert response.status_code == 401
        assert b"Bearer API Key required" in response.content

    def test_invalid_api_key(self, client):
        """Request fails with 401 if API key is invalid."""
        headers = {'HTTP_AUTHORIZATION': 'Bearer ds-live-badkey'}
        response = client.post(self.url, {}, content_type='application/json', **headers)
        assert response.status_code == 401
        assert b"Invalid or inactive API Key" in response.content

    @patch('a_proxy.views.ChatCompletionsView.DeepSeekAPI')
    def test_valid_api_key_blocking_completions(self, mock_api_class, client):
        """Test completions call works and uses mock responses."""
        # Setup mock client behavior
        mock_api_instance = MagicMock()
        mock_api_class.return_value = mock_api_instance
        
        mock_api_instance.create_chat_session.return_value = 'ds-session-123'
        mock_api_instance.chat_completion.return_value = [
            {'type': 'ready', 'response_message_id': 'msg-1'},
            {'type': 'content', 'content': 'Hello, '},
            {'type': 'content', 'content': 'this is a mock response.'},
            {'type': 'complete'}
        ]

        headers = {'HTTP_AUTHORIZATION': f'Bearer {self.raw_key}'}
        data = {
            'model': 'deepseek-chat',
            'messages': [{'role': 'user', 'content': 'Hi'}],
            'stream': False
        }
        
        response = client.post(self.url, data, content_type='application/json', **headers)
        
        assert response.status_code == 200
        res_json = response.json()
        assert res_json['choices'][0]['message']['content'] == 'Hello, this is a mock response.'
        assert res_json['model'] == 'deepseek-chat'
        
        # Assert database updated timestamps
        self.ds_token.refresh_from_db()
        assert self.ds_token.last_used_at is not None
