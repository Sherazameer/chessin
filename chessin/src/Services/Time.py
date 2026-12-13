# chessin/src/Services/Time.py
from rest_framework import status
from rest_framework.response import Response
from .User import User


class Time:
    """
    Time control selection layer.

    Responsibility:
        - Validate time control values
        - Store / retrieve selected time control in session
        - Expose valid time controls list
    """

    VALID_TIME_CONTROLS = [
        '1+1', '2+1', '3+0', '3+2', '5+0', '10+0', '10+5', '15+10',
    ]

    def __init__(self, request=None):
        self.request = request
        self._user_service = User(request)

    @property
    def user_service(self):
        if self._user_service is None:
            self._user_service = User(self.request)
        return self._user_service

    # ------------------------------------------------------------------------
    # Actor tag — delegate
    # ------------------------------------------------------------------------
    def actor_tag(self):
        return self.user_service.actor_tag()

    # ------------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------------
    def validate_time_control(self, time_control):
        if not time_control:
            return Response(
                {'error': 'Time control is required'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if time_control not in self.VALID_TIME_CONTROLS:
            return Response(
                {'error': f'Invalid time control. Valid: {self.VALID_TIME_CONTROLS}'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return None

    # ------------------------------------------------------------------------
    # Session accessors
    # ------------------------------------------------------------------------
    def get_selected_time_control(self):
        if not self.request or not getattr(self.request, 'session', None):
            return None
        return self.request.session.get('selected_time_control')

    def set_selected_time_control(self, time_control):
        self.request.session['selected_time_control'] = time_control
        return time_control

    def clear_selected_time_control(self):
        if self.request and getattr(self.request, 'session', None):
            self.request.session.pop('selected_time_control', None)

    # ------------------------------------------------------------------------
    # Public operations
    # ------------------------------------------------------------------------
    def select_time_control(self, time_control):
        err = self.validate_time_control(time_control)
        if err:
            return err
        self.set_selected_time_control(time_control)
        return Response({
            'success': True,
            'time_control': time_control,
            'message': f'Time control set to {time_control}',
        })

    def get_time_control_data(self):
        """Return current selection + available options."""
        ctx = self.user_service.get_user_context()
        return {
            'selected_time_control': self.get_selected_time_control(),
            'available_time_controls': self.VALID_TIME_CONTROLS,
            'user_context': {
                'user_id': ctx['user_id'],
                'username': ctx['username'],
            },
        }