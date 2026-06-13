from django.urls import path, include

urlpatterns = [
    # API endpoints (JSON / SSE streams only)
    path('api/', include('a_proxy.urls')),
    
    # Dashboard & User HTML UI
    path('', include('a_dashboard.urls')),
]
