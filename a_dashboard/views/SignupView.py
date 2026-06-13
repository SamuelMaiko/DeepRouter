from django.shortcuts import render, redirect
from django.views import View
from django.contrib.auth import login
from django.contrib import messages
from a_dashboard.models import CustomUser

class SignupView(View):
    def get(self, request):
        if request.user.is_authenticated:
            return redirect('dashboard')
        return render(request, 'a_dashboard/signup.html')

    def post(self, request):
        if request.user.is_authenticated:
            return redirect('dashboard')
            
        email = request.POST.get('email', '').strip().lower()
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')

        if not email or not username or not password:
            missing = []
            if not email: missing.append('email')
            if not username: missing.append('username')
            if not password: missing.append('password')
            messages.error(request, 'Please fill in all required fields.')
            return render(request, 'a_dashboard/signup.html', {'username': username, 'email': email, 'error_fields': missing})

        if CustomUser.objects.filter(email=email).exists():
            messages.error(request, 'A user with this email already exists.')
            return render(request, 'a_dashboard/signup.html', {'username': username, 'email': email, 'error_fields': ['email']})

        if CustomUser.objects.filter(username=username).exists():
            messages.error(request, 'A user with this username already exists.')
            return render(request, 'a_dashboard/signup.html', {'username': username, 'email': email, 'error_fields': ['username']})

        try:
            user = CustomUser.objects.create_user(
                email=email,
                username=username,
                password=password
            )
            login(request, user)
            messages.success(request, 'Welcome to DeepRouter!')
            return redirect('dashboard')
        except Exception as e:
            messages.error(request, f'Error creating user: {str(e)}')
            return render(request, 'a_dashboard/signup.html', {'username': username, 'email': email})
