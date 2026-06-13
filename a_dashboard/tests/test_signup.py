import pytest
from django.urls import reverse
from a_dashboard.models import CustomUser

@pytest.mark.django_db
class TestSignupView:
    def test_get_signup_page(self, client):
        """Test that the signup page renders successfully."""
        url = reverse('signup')
        response = client.get(url)
        assert response.status_code == 200
        assert b"Create Account" in response.content

    def test_signup_missing_fields(self, client):
        """Test that missing required fields displays an error."""
        url = reverse('signup')
        data = {
            'email': '',
            'username': '',
            'password': '',
            'confirm_password': ''
        }
        response = client.post(url, data)
        assert response.status_code == 200
        # Check that the error message is present in the rendered HTML response context/messages
        messages = list(response.context['messages'])
        assert len(messages) == 1
        assert str(messages[0]) == 'Please fill in all required fields.'

    def test_signup_password_mismatch(self, client):
        """Test that mismatched passwords displays an error."""
        url = reverse('signup')
        data = {
            'email': 'test@example.com',
            'username': 'testuser',
            'password': 'password123',
            'confirm_password': 'differentpassword'
        }
        response = client.post(url, data)
        assert response.status_code == 200
        messages = list(response.context['messages'])
        assert len(messages) == 1
        assert str(messages[0]) == 'Passwords do not match.'

    def test_signup_password_too_short(self, client):
        """Test that a short password displays an error."""
        url = reverse('signup')
        data = {
            'email': 'test@example.com',
            'username': 'testuser',
            'password': 'short',
            'confirm_password': 'short'
        }
        response = client.post(url, data)
        assert response.status_code == 200
        messages = list(response.context['messages'])
        assert len(messages) == 1
        assert str(messages[0]) == 'Password must be at least 8 characters long.'

    def test_signup_duplicate_email(self, client):
        """Test that signing up with an already registered email displays an error."""
        # Create an existing user
        CustomUser.objects.create_user(
            email='existing@example.com',
            username='user1',
            password='password123'
        )

        url = reverse('signup')
        data = {
            'email': 'existing@example.com',
            'username': 'user2',
            'password': 'password123',
            'confirm_password': 'password123'
        }
        response = client.post(url, data)
        assert response.status_code == 200
        messages = list(response.context['messages'])
        assert len(messages) == 1
        assert str(messages[0]) == 'A user with this email already exists.'

    def test_signup_duplicate_username(self, client):
        """Test that signing up with an already registered username displays an error."""
        # Create an existing user
        CustomUser.objects.create_user(
            email='user1@example.com',
            username='existing_username',
            password='password123'
        )

        url = reverse('signup')
        data = {
            'email': 'user2@example.com',
            'username': 'existing_username',
            'password': 'password123',
            'confirm_password': 'password123'
        }
        response = client.post(url, data)
        assert response.status_code == 200
        messages = list(response.context['messages'])
        assert len(messages) == 1
        assert str(messages[0]) == 'A user with this username already exists.'

    def test_signup_success(self, client):
        """Test a successful signup flow."""
        url = reverse('signup')
        data = {
            'email': 'newuser@example.com',
            'username': 'newuser',
            'password': 'password123',
            'confirm_password': 'password123'
        }
        response = client.post(url, data)
        # Should redirect to the dashboard view upon successful creation
        assert response.status_code == 302
        assert response.url == reverse('dashboard')

        # Assert user actually created in database
        assert CustomUser.objects.filter(email='newuser@example.com').exists()
        new_user = CustomUser.objects.get(email='newuser@example.com')
        assert new_user.username == 'newuser'
