import json
import logging
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods

from apps.accounts.models import UserProfile, Workspace


def workspace(request):
    return Workspace.objects.get_or_create(owner=request.user)[0]


def guest(user):
    return UserProfile.objects.filter(user=user, guest=True).exists()


def dataset(request, pk, ready=True):
    qs = workspace(request).datasets.all()
    if ready:
        qs = qs.filter(state="ready")
    try:
        return get_object_or_404(qs, pk=pk)
    except ValidationError as exc:
        raise Http404 from exc


def api(*methods):
    def decorator(fn):
        @login_required
        @require_http_methods(methods or ["POST"])
        @wraps(fn)
        def wrapper(request, *args, **kwargs):
            try:
                if request.content_type == "application/json":
                    request.payload = json.loads(request.body)
                    if not isinstance(request.payload, dict):
                        raise ValueError("Expected an object.")
                else:
                    request.payload = request.POST.dict()
                result = fn(request, *args, **kwargs)
                return JsonResponse(result) if isinstance(result, dict) else result
            except Http404:
                return JsonResponse({"error": "Item unavailable in this workspace."}, status=404)
            except ValueError as e:
                return JsonResponse({"error": str(e)[:280]}, status=400)
            except (KeyError, TypeError):
                return JsonResponse({"error": "Check your inputs and try again."}, status=400)
            except Exception as e:
                logging.getLogger("insight").error(
                    json.dumps({"view": fn.__name__, "failure": type(e).__name__})
                )
                return JsonResponse(
                    {"error": "Could not complete this request. Check the source and try again."},
                    status=400,
                )

        return wrapper

    return decorator
