from rest_framework import serializers

# 10^15 paise is 10 lakh crore rupees: far beyond any real wallet, far inside
# a 64-bit integer, so sums of balances can never overflow.
MAX_AMOUNT = 10**15


class StrictPaiseField(serializers.Field):
    """A positive whole number of paise. Rejects 10.5, "100", true and the like,
    instead of silently rounding or coercing them."""

    default_error_messages = {
        "invalid": "Must be a whole number of paise (a JSON integer).",
        "min_value": "Must be at least 1 paise.",
        "max_value": f"Must be at most {MAX_AMOUNT} paise.",
    }

    def to_internal_value(self, data):
        if isinstance(data, bool) or not isinstance(data, int):
            self.fail("invalid")
        if data < 1:
            self.fail("min_value")
        if data > MAX_AMOUNT:
            self.fail("max_value")
        return data

    def to_representation(self, value):
        return value


class StrictIdField(serializers.Field):
    default_error_messages = {"invalid": "Must be an account id (a positive JSON integer)."}

    def to_internal_value(self, data):
        if isinstance(data, bool) or not isinstance(data, int) or data < 1:
            self.fail("invalid")
        return data

    def to_representation(self, value):
        return value


class CreateAccountSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)


class DepositSerializer(serializers.Serializer):
    amount = StrictPaiseField()


class TransferSerializer(serializers.Serializer):
    from_account = StrictIdField()
    to_account = StrictIdField()
    amount = StrictPaiseField()
