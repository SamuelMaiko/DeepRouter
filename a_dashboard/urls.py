from django.urls import path
from .views import DashboardView, SignupView, LoginView, LogoutView, ValidateFieldView

urlpatterns = [
    path('', DashboardView.as_view(), name='dashboard'),
    path('login/', LoginView.as_view(), name='login'),
    path('signup/', SignupView.as_view(), name='signup'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('validate-field/', ValidateFieldView.as_view(), name='validate_field'),
]
