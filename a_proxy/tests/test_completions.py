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
        mock_api_instance.delete_chat_session.assert_called_once_with('ds-session-123')

    @patch('a_proxy.views.ChatCompletionsView.DeepSeekAPI')
    def test_blocking_tool_calls_and_full_messages_serialization(self, mock_api_class, client):
        import json as _json

        mock_api_instance = MagicMock()
        mock_api_class.return_value = mock_api_instance
        mock_api_instance.create_chat_session.return_value = 'ds-session-tools'
        mock_api_instance.chat_completion.return_value = [
            {'type': 'ready', 'response_message_id': 'msg-t1'},
            {'type': 'content', 'content': '<tool_calls>[{"name": "calculate", "arguments": {"expression": "2+2"}}]</tool_calls>'},
            {'type': 'complete'},
        ]

        headers = {'HTTP_AUTHORIZATION': f'Bearer {self.raw_key}'}
        data = {
            'model': 'deepseek-chat',
            'messages': [
                {'role': 'system', 'content': 'Be concise.'},
                {'role': 'user', 'content': 'What is 2+2?'},
            ],
            'tools': [{
                'type': 'function',
                'function': {
                    'name': 'calculate',
                    'description': 'Evaluate math',
                    'parameters': {'type': 'object', 'properties': {'expression': {'type': 'string'}}},
                },
            }],
            'stream': False,
        }
        response = client.post(self.url, data, content_type='application/json', **headers)
        assert response.status_code == 200
        res_json = response.json()
        choice = res_json['choices'][0]
        assert choice['finish_reason'] == 'tool_calls'
        assert choice['message']['content'] is None
        tc = choice['message']['tool_calls'][0]
        assert tc['function']['name'] == 'calculate'
        assert _json.loads(tc['function']['arguments']) == {'expression': '2+2'}

        sent_prompt = mock_api_instance.chat_completion.call_args.kwargs['prompt']
        assert 'Be concise.' in sent_prompt
        assert 'AVAILABLE TOOLS' in sent_prompt

    def test_create_chat_session_supports_nested_chat_session_id(self):
        from a_proxy.utils.api import DeepSeekAPI

        api = DeepSeekAPI('tok-test')
        with patch.object(api, '_make_request', return_value={
            'code': 0,
            'data': {'biz_data': {'chat_session': {'id': 'nested-sid-99'}}},
        }):
            assert api.create_chat_session() == 'nested-sid-99'

    def test_parse_tool_calls_repairs_missing_closing_bracket(self):
        from a_proxy.utils.openai_tools import parse_tool_calls

        tools = [{'type': 'function', 'function': {'name': 'query_data', 'parameters': {}}}]
        broken = '<tool_calls>[{"name": "query_data", "arguments": {"entity": "transactions", "limit": 50}}</tool_calls>'
        content, calls, finish = parse_tool_calls(broken, tools)
        assert finish == 'tool_calls'
        assert content is None
        assert calls and calls[0]['function']['name'] == 'query_data'

    @patch('a_proxy.views.ChatCompletionsView.DeepSeekAPI')
    def test_null_last_used_token_is_picked_first_in_rotation(self, mock_api_class, client):
        token2 = DeepSeekToken.objects.create(token_value='second-never-used-token', is_active=True, last_used_at=None)
        mock_api = MagicMock()
        mock_api_class.return_value = mock_api
        mock_api.create_chat_session.return_value = 'ds-rot-1'
        mock_api.chat_completion.return_value = [{'type': 'content', 'content': 'ok'}, {'type': 'complete'}]

        headers = {'HTTP_AUTHORIZATION': f'Bearer {self.raw_key}'}
        resp = client.post(
            self.url,
            {'model': 'deepseek-chat', 'messages': [{'role': 'user', 'content': 'hi'}], 'stream': False},
            content_type='application/json',
            **headers,
        )
        assert resp.status_code == 200
        mock_api_class.assert_called_once_with('second-never-used-token')
        token2.refresh_from_db()
        assert token2.last_used_at is not None

    def test_parse_dsml_tool_calls_fallback(self):
        import json
        from a_proxy.utils.openai_tools import parse_tool_calls

        tools = [
            {'type': 'function', 'function': {'name': 'search_conversation_history', 'parameters': {}}},
            {'type': 'function', 'function': {'name': 'search_memory', 'parameters': {}}},
        ]
        dsml = (
            '<｜｜DSML｜｜ calls>\n'
            '<｜｜DSML｜｜ invoke name="search_conversation_history">\n'
            '<｜｜DSML｜｜ parameter name="query" string="true">weekly expense account</｜｜DSML｜｜ parameter>\n'
            '<｜｜DSML｜｜ parameter name="limit" string="false">10</｜｜DSML｜｜ parameter>\n'
            '</｜｜DSML｜｜ invoke>\n'
            '<｜｜DSML｜｜ invoke name="search_memory">\n'
            '<｜｜DSML｜｜ parameter name="query" string="true">weekly expense</｜｜DSML｜｜ parameter>\n'
            '</｜｜DSML｜｜ invoke>\n'
            '</｜｜DSML｜｜ calls>'
        )
        content, calls, finish = parse_tool_calls(dsml, tools)
        assert finish == 'tool_calls'
        assert content is None
        assert len(calls) == 2
        assert calls[0]['function']['name'] == 'search_conversation_history'
        assert json.loads(calls[0]['function']['arguments']) == {'query': 'weekly expense account', 'limit': 10}
        assert calls[1]['function']['name'] == 'search_memory'
        assert json.loads(calls[1]['function']['arguments']) == {'query': 'weekly expense'}
