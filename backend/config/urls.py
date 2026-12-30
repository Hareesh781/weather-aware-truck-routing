from django.conf import settings
from django.http import FileResponse, HttpResponse
from django.urls import path

from planner.views import GeocodeView, HealthView, PlanView


def index(_request):
    page = settings.FRONTEND_DIST / "index.html"
    if not page.exists():
        return HttpResponse("API is running. Build the frontend to serve it here.")
    return FileResponse(page.open("rb"), content_type="text/html")


urlpatterns = [
    path("api/health", HealthView.as_view()),
    path("api/geocode", GeocodeView.as_view()),
    path("api/plan", PlanView.as_view()),
    path("", index),
]
