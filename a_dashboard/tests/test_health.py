from django.urls import reverse
from rest_framework import status
import pytest

@pytest.mark.django_db
def test_health_check_endpoint(client):
    url = reverse('health_check')
    response = client.get(url)
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "healthy"}
