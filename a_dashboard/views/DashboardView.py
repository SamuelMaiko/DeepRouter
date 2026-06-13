from django.shortcuts import render, redirect
from django.views.generic import TemplateView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.db.models import Avg
from a_proxy.models import APIKey, APIRequestLog

class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'a_dashboard/dashboard.html'
    login_url = '/login/'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['api_keys'] = APIKey.objects.filter(user=self.request.user).order_by('-created_at')
        context['active_tab'] = self.kwargs.get('tab', 'keys')
        
        logs = APIRequestLog.objects.filter(user=self.request.user)
        total_requests = logs.count()
        
        if total_requests > 0:
            success_count = logs.filter(status_code__lt=400).count()
            success_rate = f"{(success_count / total_requests) * 100:.1f}%"
            avg_lat = logs.aggregate(Avg('latency'))['latency__avg']
            average_latency = f"{int(avg_lat)}ms" if avg_lat is not None else "0ms"
        else:
            success_rate = "100%"
            average_latency = "0ms"
            
        context['stats'] = {
            'total_requests': total_requests,
            'success_rate': success_rate,
            'average_latency': average_latency,
        }
        context['request_logs'] = logs.order_by('-timestamp')[:50]

        # Calculate 24-hour request distribution (8 intervals of 3 hours)
        from django.utils import timezone
        from datetime import timedelta
        
        now = timezone.now()
        intervals = []
        counts = []
        
        for i in range(8):
            start = now - timedelta(hours=24 - (i * 3))
            end = start + timedelta(hours=3)
            count = logs.filter(timestamp__gte=start, timestamp__lt=end).count()
            counts.append(count)
            intervals.append({
                "label": end.strftime("%H:%M"),
                "count": count
            })
            
        max_count = max(counts) if counts else 0
        request_distribution = []
        for item in intervals:
            height = int((item["count"] / max_count) * 100) if max_count > 0 else 0
            request_distribution.append({
                "label": item["label"],
                "height": height
            })
            
        context['request_distribution'] = request_distribution

        scheme = self.request.scheme
        host = self.request.get_host()
        context['api_base_url'] = f"{scheme}://{host}/api/v1"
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
