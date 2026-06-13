from django.shortcuts import redirect
from django.views import View
from django.contrib.auth import logout
from django.contrib import messages

class LogoutView(View):
    def get(self, request):
        logout(request)
        messages.success(request, 'Logged out successfully.')
        return redirect('login')
