from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from a_proxy.models import APIKey
from a_proxy.serializers import APIKeySerializer

class APIKeyView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        keys = APIKey.objects.filter(user=request.user)
        serializer = APIKeySerializer(keys, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        raw_key = APIKey.generate_key_string()
        key_hash = APIKey.hash_key(raw_key)
        
        name = request.data.get('name', 'Default Key')
        prefix = raw_key[:12]

        key_obj = APIKey.objects.create(
            user=request.user,
            name=name,
            key_prefix=prefix,
            key_hash=key_hash
        )

        serializer = APIKeySerializer(key_obj)
        data = serializer.data
        data['raw_key'] = raw_key  # Returned once on creation
        return Response(data, status=status.HTTP_201_CREATED)
