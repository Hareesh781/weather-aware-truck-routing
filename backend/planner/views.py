from rest_framework.response import Response
from rest_framework.views import APIView

from . import geocoding
from .serializers import PlanRequestSerializer
from .service import plan_trip


class HealthView(APIView):
    def get(self, _request):
        return Response({"status": "ok"})


class GeocodeView(APIView):
    def get(self, request):
        query = request.query_params.get("q", "").strip()[:120]
        return Response({"places": geocoding.search(query) if len(query) >= 2 else []})


class PlanView(APIView):
    def post(self, request):
        serializer = PlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(plan_trip(**serializer.validated_data))
