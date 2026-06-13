import pytest
from django.urls import reverse
from a_dashboard.models import CustomUser

@pytest.mark.django_db
def test_signup_duplicate_constraints(client):
    """Test that signing up with an already registered email or username triggers the correct validation error."""
    # 1. Setup an existing user
    CustomUser.objects.create_user(
        email='existing@example.com',
        username='existing_user',
        password='password123'
    )
    
    url = reverse('signup')

    # 2. Test duplicate email validation
    response = client.post(url, {
        'email': 'existing@example.com',
        'username': 'unique_user',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    messages = list(response.context['messages'])
    assert len(messages) == 1
    assert str(messages[0]) == 'A user with this email already exists.'

    # 3. Test duplicate username validation
    response = client.post(url, {
        'email': 'unique@example.com',
        'username': 'existing_user',
        'password': 'password123',
        'confirm_password': 'password123'
    })
    messages = list(response.context['messages'])
    assert len(messages) == 1
    assert str(messages[0]) == 'A user with this username already exists.'
