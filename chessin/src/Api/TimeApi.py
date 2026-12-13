# chessin/src/Api/TimeApi.py
from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.decorators import action

from chessin.src.Services.Time import Time
from chessin.src.authentication import DualAuthentication, CookieJWTAuthentication


class TimeApiViewSet(viewsets.ViewSet):
    """
    Time control API.

    Endpoints:
        GET    /api/time/                  → current selection + options
        POST   /api/time/select/           → select a time control
        DELETE /api/time/clear/            → clear selection
    """

    authentication_classes = [DualAuthentication, CookieJWTAuthentication]
    permission_classes     = [IsAuthenticated]

    @property
    def time_service(self):
        if getattr(self, '_time_service', None) is None:
            self._time_service = Time(self.request)
        return self._time_service

    # ------------------------------------------------------------------------
    # Response wrapper
    # ------------------------------------------------------------------------
    def _tagged(self, payload, status_code=status.HTTP_200_OK):
        tag, msg = self.time_service.actor_tag()
        if isinstance(payload, dict):
            merged = {**payload}
            merged.setdefault('message', msg)
            merged.setdefault('actor', tag)
            return Response(merged, status=status_code)
        return Response(
            {'actor': tag, 'message': msg, 'data': payload},
            status=status_code,
        )

    def _retag(self, resp):
        if not isinstance(resp, Response):
            return resp
        return self._tagged(resp.data, resp.status_code)

    # ========================================================================
    # GET /api/time/
    # ========================================================================
    def list(self, request):
        return self._tagged(self.time_service.get_time_control_data())

    # ========================================================================
    # POST /api/time/select/
    # ========================================================================
    @action(detail=False, methods=['post'], url_path='select')
    def select(self, request):
        tc = request.data.get('time_control') if isinstance(request.data, dict) else None
        return self._retag(self.time_service.select_time_control(tc))

    # ========================================================================
    # DELETE /api/time/clear/
    # ========================================================================
    @action(detail=False, methods=['delete'], url_path='clear')
    def clear(self, request):
        self.time_service.clear_selected_time_control()
        return self._tagged({'success': True, 'message': 'Time control cleared'})