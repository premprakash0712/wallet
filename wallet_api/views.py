from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import services
from .idempotency import respond
from .serializers import CreateAccountSerializer, DepositSerializer, TransferSerializer


def _invalid(serializer):
    return Response(
        {"error": {"code": "invalid_request", "message": "Request body is invalid.",
                   "fields": serializer.errors}},
        status=400,
    )


@api_view(["POST"])
def create_account(request):
    serializer = CreateAccountSerializer(data=request.data)
    if not serializer.is_valid():
        return _invalid(serializer)
    data = serializer.validated_data
    return respond(request, data, lambda: services.create_account(data["name"]), success_status=201)


@api_view(["GET"])
def get_account(request, account_id):
    try:
        return Response(services.account_body(services.get_account(account_id)))
    except services.WalletError as err:
        return Response(err.as_body(), status=err.status_code)


@api_view(["POST"])
def deposit(request, account_id):
    serializer = DepositSerializer(data=request.data)
    if not serializer.is_valid():
        return _invalid(serializer)
    data = serializer.validated_data
    return respond(request, data, lambda: services.deposit(account_id, data["amount"]))


@api_view(["POST"])
def transfer(request):
    serializer = TransferSerializer(data=request.data)
    if not serializer.is_valid():
        return _invalid(serializer)
    data = serializer.validated_data
    return respond(
        request,
        data,
        lambda: services.transfer(data["from_account"], data["to_account"], data["amount"]),
        success_status=201,
    )
