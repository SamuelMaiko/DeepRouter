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
        
        # Fetch and decrypt keys for the table
        api_keys = APIKey.objects.filter(user=self.request.user).order_by('-created_at')
        for key in api_keys:
            key.decrypted_key = key.decrypt_val()
        context['api_keys'] = api_keys
        
        context['active_tab'] = self.kwargs.get('tab', 'keys')
        
        if 'new_raw_key' in self.request.session:
            context['new_raw_key'] = self.request.session.pop('new_raw_key')
            context['new_key_name'] = self.request.session.pop('new_key_name', '')
            context['new_key_id'] = self.request.session.pop('new_key_id', None)
        
        logs = APIRequestLog.objects.filter(user=self.request.user)
        
        # Filter by API key if provided
        selected_key_id = self.request.GET.get('api_key_id')
        if selected_key_id:
            try:
                selected_key_id = int(selected_key_id)
                logs = logs.filter(api_key_id=selected_key_id)
                context['selected_key_id'] = selected_key_id
            except (ValueError, TypeError):
                pass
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
        # Also expose flat lists for ApexCharts
        context['chart_labels'] = [item["label"] for item in intervals]
        context['chart_counts'] = [item["count"] for item in intervals]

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
            last_4 = raw_key[-4:]
            encrypted_val = APIKey.encrypt_val(raw_key)
            
            key_obj = APIKey.objects.create(
                user=request.user,
                name=name,
                key_prefix=prefix,
                last_four=last_4,
                key_hash=key_hash,
                encrypted_value=encrypted_val,
                is_active=True
            )
            
            request.session['new_raw_key'] = raw_key
            request.session['new_key_name'] = name
            request.session['new_key_id'] = key_obj.id
            messages.success(request, f"API Key '{name}' generated successfully!")
            
        elif action == 'rename':
            key_id = request.POST.get('key_id')
            new_name = request.POST.get('name', '').strip()
            if not new_name:
                messages.error(request, "Key name cannot be empty.")
            else:
                try:
                    key = APIKey.objects.get(id=key_id, user=request.user)
                    old_name = key.name
                    key.name = new_name
                    key.save()
                    messages.success(request, f"API Key '{old_name}' renamed to '{new_name}' successfully.")
                except APIKey.DoesNotExist:
                    messages.error(request, "API Key not found.")
                    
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
