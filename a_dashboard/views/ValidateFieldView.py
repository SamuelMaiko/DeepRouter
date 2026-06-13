from django.http import JsonResponse
from django.views import View
from a_dashboard.models import CustomUser

class ValidateFieldView(View):
    def get(self, request, *args, **kwargs):
        field = request.GET.get('field', '').strip()
        value = request.GET.get('value', '').strip().lower()

        if not field or not value:
            return JsonResponse({'valid': True})

        if field == 'email':
            if CustomUser.objects.filter(email=value).exists():
                return JsonResponse({
                    'valid': False,
                    'message': 'A user with this email already exists.'
                })
        elif field == 'username':
            if CustomUser.objects.filter(username=value).exists():
                return JsonResponse({
                    'valid': False,
                    'message': 'A user with this username already exists.'
                })

        return JsonResponse({'valid': True})
