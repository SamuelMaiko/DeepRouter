from rest_framework import serializers
from a_proxy.models import APIKey

class APIKeySerializer(serializers.ModelSerializer):
    class Meta:
        model = APIKey
        fields = ['id', 'name', 'key_prefix', 'is_active', 'created_at']
        read_only_fields = ['id', 'key_prefix', 'created_at']
