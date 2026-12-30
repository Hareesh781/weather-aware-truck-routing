from django.utils.dateparse import parse_datetime
from rest_framework import serializers

from .geometry import haversine

INTERVALS_MI = (10, 25, 50)
MAX_LOAD_LB = 80_000


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=200)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class LocalDateTimeField(serializers.Field):
    """A wall-clock time with no zone, e.g. 2027-01-05T08:00, read at the origin."""

    def to_internal_value(self, value):
        try:
            parsed = parse_datetime(value)
        except (TypeError, ValueError):
            parsed = None
        if parsed is None or parsed.tzinfo is not None:
            raise serializers.ValidationError("Enter a departure date and time.")
        return parsed

    def to_representation(self, value):
        return value.isoformat()


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = LocalDateTimeField()
    interval_mi = serializers.ChoiceField(choices=INTERVALS_MI, default=25)
    load_lb = serializers.FloatField(
        min_value=0,
        max_value=MAX_LOAD_LB,
        error_messages={
            "invalid": "Enter the load weight in pounds.",
            "min_value": "Load weight cannot be negative.",
            "max_value": f"Load weight cannot be more than {MAX_LOAD_LB:,} lb.",
        },
    )

    def validate(self, data):
        ends = [(data[k]["lat"], data[k]["lon"]) for k in ("origin", "destination")]
        if haversine(*ends) < 1:
            raise serializers.ValidationError("Origin and destination must be at least 1 mile apart.")
        return data
