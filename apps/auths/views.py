from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.auths.constants import ACCESS_TOKEN_HEADER, REFRESH_TOKEN_HEADER
from apps.auths.serializers import (
    LoginSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    UserSerializer,
)
from apps.common.mixins import ValidatedDataMixin

# register and login are open to everyone. They also ignore the
# Authorization header: an old token must not block a new login.
OPEN_ACTION = {'permission_classes': [AllowAny], 'authentication_classes': []}


class UserViewSet(ValidatedDataMixin, viewsets.ViewSet):
    """Register, log in and read or change the own profile."""

    @action(detail=False, methods=['post'], **OPEN_ACTION)
    def register(self, request: Request) -> Response:
        serializer = self.validated_serializer(
            RegisterSerializer, request.data
        )
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'], **OPEN_ACTION)
    def login(self, request: Request) -> Response:
        serializer = self.validated_serializer(LoginSerializer, request.data)
        user = serializer.validated_data['user']
        refresh = RefreshToken.for_user(user)
        # The tokens go to the headers, the body has only the user's data.
        return Response(
            UserSerializer(user).data,
            headers={
                ACCESS_TOKEN_HEADER: str(refresh.access_token),
                REFRESH_TOKEN_HEADER: str(refresh),
            },
        )

    @action(detail=False, methods=['get', 'patch'])
    def me(self, request: Request) -> Response:
        """GET: the own profile. PATCH: change first_name and last_name."""
        if request.method == 'PATCH':
            serializer = self.validated_serializer(
                ProfileUpdateSerializer,
                request.data,
                instance=request.user,
                partial=True,
            )
            serializer.save()
        return Response(UserSerializer(request.user).data)


class RefreshTokenView(TokenRefreshView):
    """Simple JWT's refresh view, but the new access token is a header.

    The ready view puts the token into the body. The parent ``post()`` does
    the work, then the token is moved from the body to the header.
    """

    def post(
        self, request: Request, *args: object, **kwargs: object
    ) -> Response:
        response = super().post(request, *args, **kwargs)
        response[ACCESS_TOKEN_HEADER] = response.data.pop('access')
        return response
