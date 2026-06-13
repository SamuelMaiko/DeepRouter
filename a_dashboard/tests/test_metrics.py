import pytest
from unittest.mock import patch, MagicMock
from django.urls import reverse
from a_dashboard.models import CustomUser
from a_proxy.models import APIKey, DeepSeekToken, APIRequestLog

@pytest.mark.django_db
class TestDashboardMetrics:
    @pytest.fixture(autouse=True)
    def setup_method(self):
        self.user = CustomUser.objects.create_user(
            email='dev_metrics@example.com',
            username='dev_metrics',
            password='password123'
        )
        
        self.raw_key = APIKey.generate_key_string()
        self.key_hash = APIKey.hash_key(self.raw_key)
        self.api_key = APIKey.objects.create(
            user=self.user,
            name='Metrics Key',
            key_prefix=self.raw_key[:12],
            key_hash=self.key_hash,
            is_active=True
        )

        self.ds_token = DeepSeekToken.objects.create(
            token_value='mock-token-metrics',
            is_active=True
        )

    def test_dashboard_view_aggregates_correctly(self, client):
        """Test that the dashboard aggregates statistics and fetches logs for the logged-in user."""
        # 1. Log in the user
        client.login(email='dev_metrics@example.com', password='password123')
        
        # 2. Setup mock request logs in the database
        APIRequestLog.objects.create(
            user=self.user,
            api_key=self.api_key,
            endpoint='/v1/chat/completions',
            status_code=200,
            latency=150,
            model='deepseek-chat',
            prompt_tokens=10,
            completion_tokens=20,
            total_tokens=30
        )
        APIRequestLog.objects.create(
            user=self.user,
            api_key=self.api_key,
            endpoint='/v1/chat/completions',
            status_code=502,
            latency=250,
            model='deepseek-reasoner',
            prompt_tokens=15,
            completion_tokens=0,
            total_tokens=15
        )

        url = reverse('dashboard')
        response = client.get(url)
        
        assert response.status_code == 200
        stats = response.context['stats']
        assert stats['total_requests'] == 2
        assert stats['success_rate'] == '50.0%'
        assert stats['average_latency'] == '200ms'
        
        logs = list(response.context['request_logs'])
        assert len(logs) == 2
        assert logs[0].model == 'deepseek-reasoner'  # ordered by -timestamp

        # Verify request distribution counts
        dist = response.context['request_distribution']
        assert len(dist) == 8
        # Make sure at least one bar has 100% height since we created logs
        assert any(bar['height'] == 100 for bar in dist)

    @patch('a_proxy.views.ChatCompletionsView.DeepSeekAPI')
    def test_completions_logging_blocking(self, mock_api_class, client):
        """Test that a blocking completions call successfully logs to APIRequestLog."""
        mock_api_instance = MagicMock()
        mock_api_class.return_value = mock_api_instance
        mock_api_instance.create_chat_session.return_value = 'session-999'
        mock_api_instance.chat_completion.return_value = [
            {'type': 'ready', 'response_message_id': 'msg-999'},
            {'type': 'content', 'content': 'Hello metrics'},
            {'type': 'complete'}
        ]

        url = reverse('chat_completions')
        headers = {'HTTP_AUTHORIZATION': f'Bearer {self.raw_key}'}
        data = {
            'model': 'deepseek-chat',
            'messages': [{'role': 'user', 'content': 'Hello'}],
            'stream': False
        }
        
        # Confirm no logs initially
        assert APIRequestLog.objects.filter(user=self.user).count() == 0

        response = client.post(url, data, content_type='application/json', **headers)
        
        assert response.status_code == 200
        
        # Confirm log was created
        logs = APIRequestLog.objects.filter(user=self.user)
        assert logs.count() == 1
        log = logs.first()
        assert log.status_code == 200
        assert log.endpoint == '/v1/chat/completions'
        assert log.model == 'deepseek-chat'
        assert log.latency >= 0
        assert log.prompt_tokens == 1  # 'Hello' is 1 word, 1 * 1.3 = 1 token
        assert log.completion_tokens == 2  # 'Hello metrics' is 2 words, 2 * 1.3 = 2 tokens

    def test_dashboard_url_routed_tabs(self, client):
        """Test that different dashboard URL paths load the correct active tab state."""
        client.login(email='dev_metrics@example.com', password='password123')

        # 1. Main Dashboard -> keys tab
        response = client.get(reverse('dashboard'))
        assert response.status_code == 200
        assert response.context['active_tab'] == 'keys'
        assert 'api_base_url' in response.context
        assert response.context['api_base_url'].endswith('/api/v1')

        # 2. Usage logs tab
        response = client.get(reverse('dashboard_usage'))
        assert response.status_code == 200
        assert response.context['active_tab'] == 'usage'
        assert response.context['api_base_url'].endswith('/api/v1')

        # 3. Documentation tab
        response = client.get(reverse('dashboard_docs'))
        assert response.status_code == 200
        assert response.context['active_tab'] == 'docs'
        assert response.context['api_base_url'].endswith('/api/v1')

    def test_rename_api_key(self, client):
        """Test that posting a rename action updates the key name in the database."""
        client.login(email='dev_metrics@example.com', password='password123')
        
        # 1. Create key
        key = APIKey.objects.create(
            user=self.user,
            name='Old Name',
            key_prefix='ds-live-1234',
            key_hash='dummy-hash-123',
            last_four='abcd',
            is_active=True
        )
        
        # 2. Rename key
        response = client.post(reverse('dashboard'), {
            'action': 'rename',
            'key_id': key.id,
            'name': 'New Super Name'
        })
        assert response.status_code == 302  # redirect
        
        # Verify renamed in database
        key.refresh_from_db()
        assert key.name == 'New Super Name'

    def test_dashboard_view_filters_by_api_key_id(self, client):
        """Test that passing api_key_id in GET request filters request logs and stats."""
        client.login(email='dev_metrics@example.com', password='password123')
        
        # 1. Create a second key
        other_key = APIKey.objects.create(
            user=self.user,
            name='Other Key',
            key_prefix='ds-live-5678',
            key_hash='dummy-hash-567',
            last_four='efgh',
            is_active=True
        )

        # 2. Setup logs for both keys
        APIRequestLog.objects.create(
            user=self.user,
            api_key=self.api_key,
            endpoint='/v1/chat/completions',
            status_code=200,
            latency=100,
            model='deepseek-chat'
        )
        APIRequestLog.objects.create(
            user=self.user,
            api_key=other_key,
            endpoint='/v1/chat/completions',
            status_code=200,
            latency=300,
            model='deepseek-chat'
        )

        # 3. GET request without filter -> returns all
        response = client.get(reverse('dashboard_usage'))
        assert response.status_code == 200
        assert response.context['stats']['total_requests'] == 2
        assert response.context['stats']['average_latency'] == '200ms'

        # 4. GET request with api_key_id filter for other_key
        response = client.get(reverse('dashboard_usage') + f'?api_key_id={other_key.id}')
        assert response.status_code == 200
        assert response.context['stats']['total_requests'] == 1
        assert response.context['stats']['average_latency'] == '300ms'
        assert response.context['selected_key_id'] == other_key.id



