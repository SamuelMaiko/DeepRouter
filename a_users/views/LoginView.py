from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from a_users.serializers import LoginSerializer

class LoginView(APIView):
    """
    API view to handle user login.
    """

    def post(self, request):
        serializer = LoginSerializer(data=request.data)

        if serializer.is_valid():
            login_data = serializer.save()
            return Response(login_data, status=status.HTTP_200_OK)

        return Response(
            {'message': list(serializer.errors.values())[0][0] if serializer.errors else 'Login failed'},
            status=status.HTTP_400_BAD_REQUEST
        )
