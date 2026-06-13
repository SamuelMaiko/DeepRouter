from django.views.generic import TemplateView

class DashboardView(TemplateView):
    template_name = 'a_proxy/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Mock data for UI design representation
        context['mock_keys'] = [
            {'name': 'Production API Key', 'prefix': 'ds-live-x9RW...', 'created_at': 'June 12, 2026', 'is_active': True},
            {'name': 'Testing API Key', 'prefix': 'ds-live-8hJn...', 'created_at': 'June 13, 2026', 'is_active': True},
        ]
        context['mock_stats'] = {
            'total_requests': 1542,
            'success_rate': '99.4%',
            'average_latency': '420ms',
        }
        return context
