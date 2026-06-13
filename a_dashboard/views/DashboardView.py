from django.shortcuts import render, redirect
from django.views.generic import TemplateView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from a_proxy.models import APIKey

class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'a_dashboard/dashboard.html'
    login_url = '/login/'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['api_keys'] = APIKey.objects.filter(user=self.request.user).order_by('-created_at')
        context['stats'] = {
            'total_requests': 1542,
            'success_rate': '99.4%',
            'average_latency': '420ms',
        }
        return context

    def post(self, request, *args, **kwargs):
        action = request.POST.get('action')
        
        if action == 'generate':
            name = request.POST.get('name', '').strip() or 'Default Key'
            raw_key = APIKey.generate_key_string()
            key_hash = APIKey.hash_key(raw_key)
            prefix = raw_key[:12]
            
            APIKey.objects.create(
                user=request.user,
                name=name,
                key_prefix=prefix,
                key_hash=key_hash,
                is_active=True
            )
            
            # Store the raw key in session so we can display it once on reload
            request.session['new_raw_key'] = raw_key
            messages.success(request, f"API Key '{name}' generated successfully!")
            
        elif action == 'toggle':
            key_id = request.POST.get('key_id')
            try:
                key = APIKey.objects.get(id=key_id, user=request.user)
                key.is_active = not key.is_active
                key.save()
                status_str = "activated" if key.is_active else "deactivated"
                messages.success(request, f"API Key '{key.name}' {status_str} successfully.")
            except APIKey.DoesNotExist:
                messages.error(request, "API Key not found.")
                
        elif action == 'delete':
            key_id = request.POST.get('key_id')
            try:
                key = APIKey.objects.get(id=key_id, user=request.user)
                key.delete()
                messages.success(request, f"API Key deleted successfully.")
            except APIKey.DoesNotExist:
                messages.error(request, "API Key not found.")
                
        return redirect('dashboard')
