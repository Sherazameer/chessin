from rest_framework import viewsets, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.decorators import action
from django.apps import apps
from chessin.src.Services.Account import Account
from chessin.src.authentication import DualAuthentication, CookieJWTAuthentication
import logging
logger = logging.getLogger(__name__)


class AccountApi(viewsets.ViewSet):

    authentication_classes = [DualAuthentication, CookieJWTAuthentication]
    permission_classes     = [IsAuthenticated]

    @property
    def account_service(self):
        if getattr(self, '_account_service', None) is None:
            self._account_service = Account(self.request)
        return self._account_service

    def get_account_model(self):
        try:
            return apps.get_model('chessin', 'Account')
        except LookupError:
            from chessin.models.db_account import Account
            return Account

    def get_permissions(self):
        return [IsAuthenticated()]

    def _tagged(self, payload, status_code=status.HTTP_200_OK):
        """Attach actor tag/message to any response body."""
        tag, message = self.account_service.actor_tag()
        if isinstance(payload, dict):
            merged = {**payload}
            merged.setdefault('message', message)
            merged.setdefault('actor', tag)
            return Response(merged, status=status_code)

        if isinstance(payload, list):
            return Response(
                {'actor': tag, 'message': message, 'data': payload},
                status=status_code,
            )

        return Response(
            {'actor': tag, 'message': message, 'data': payload},
            status=status_code,
        )

    # ---------- CREATE ----------
    def create(self, request):
        try:
            err = self.account_service.verify_user_permission(action='create')
            if err: return err

            err = self.account_service.validate_account_fields(
                request.data, ['phone', 'address', 'post'])
            if err: return err

            if self.account_service.check_account_exists(request.user):
                return self._tagged({'error': 'Account already exists for this user'},
                                    status.HTTP_400_BAD_REQUEST)

            account = self.account_service.create_account_object(request.data, request.user)
            return self._tagged({
                'message': 'Account created successfully',
                'account': self.account_service.get_account_data(account),
            }, status.HTTP_201_CREATED)
        except Exception as e:
            logger.exception('create account error')
            return self._tagged({'error': f'Failed to create account: {e}'},
                                status.HTTP_500_INTERNAL_SERVER_ERROR)

    # ---------- LIST ----------
    def list(self, request):
        try:
            err = self.account_service.verify_user_permission(action='read')  # user_id None → ok
            if err: return err

            Account = self.get_account_model()
            if request.user.is_staff:
                accounts = Account.objects.select_related('user').all()
            else:
                accounts = Account.objects.select_related('user').filter(user=request.user)

            data = [self.account_service.get_account_data(a) for a in accounts]
            return self._tagged(data)
        except Exception as e:
            logger.exception('list accounts error')
            return self._tagged({'error': f'Failed to list accounts: {e}'},
                                status.HTTP_500_INTERNAL_SERVER_ERROR)

    # ---------- RETRIEVE ----------
    def retrieve(self, request, pk=None):
        try:
            Account = self.get_account_model()
            try:
                account = Account.objects.get(id=pk)
            except Account.DoesNotExist:
                return self._tagged({'error': 'Account not found'}, status.HTTP_404_NOT_FOUND)

            err = self.account_service.verify_user_permission(account.user.id, action='read')
            if err: return err

            return self._tagged(self.account_service.get_account_data(account))
        except Exception as e:
            logger.exception('retrieve account error')
            return self._tagged({'error': f'Failed to retrieve account: {e}'},
                                status.HTTP_500_INTERNAL_SERVER_ERROR)

    # ---------- UPDATE ----------
    def update(self, request, pk=None):
        try:
            Account = self.get_account_model()
            try:
                account = Account.objects.get(id=pk)
            except Account.DoesNotExist:
                return self._tagged({'error': 'Account not found'}, status.HTTP_404_NOT_FOUND)

            err = self.account_service.verify_user_permission(account.user.id, action='update')
            if err: return err

            err = self.account_service.validate_account_fields(
                request.data, ['phone', 'address', 'post'])
            if err: return err

            account.phone   = request.data.get('phone',   account.phone)
            account.address = request.data.get('address', account.address)
            account.post    = request.data.get('post',    account.post)
            account.save()

            return self._tagged({
                'message': 'Account updated successfully',
                'account': self.account_service.get_account_data(account),
            })
        except Exception as e:
            logger.exception('update account error')
            return self._tagged({'error': f'Failed to update account: {e}'},
                                status.HTTP_500_INTERNAL_SERVER_ERROR)

    # ---------- PARTIAL UPDATE ----------
    def partial_update(self, request, pk=None):
        try:
            Account = self.get_account_model()
            try:
                account = Account.objects.get(id=pk)
            except Account.DoesNotExist:
                return self._tagged({'error': 'Account not found'}, status.HTTP_404_NOT_FOUND)

            err = self.account_service.verify_user_permission(account.user.id, action='update')
            if err: return err

            # ═══════════════════════════════════════════════════════════
            # ✅ FIX #10: empty-string validation — `create` jaisa strict
            # ═══════════════════════════════════════════════════════════
            for f in ('phone', 'address', 'post'):
                if f in request.data:
                    if not request.data[f]:
                        return self._tagged(
                            {'error': f'{f} cannot be empty'},
                            status.HTTP_400_BAD_REQUEST,
                        )
                    setattr(account, f, request.data[f])
            account.save()

            return self._tagged({
                'message': 'Account updated successfully',
                'account': self.account_service.get_account_data(account),
            })
        except Exception as e:
            logger.exception('partial_update account error')
            return self._tagged({'error': f'Failed to update account: {e}'},
                                status.HTTP_500_INTERNAL_SERVER_ERROR)

    # ---------- DESTROY ----------
    def destroy(self, request, pk=None):
        try:
            Account = self.get_account_model()
            try:
                account = Account.objects.get(id=pk)
            except Account.DoesNotExist:
                return self._tagged({'error': 'Account not found'}, status.HTTP_404_NOT_FOUND)

            err = self.account_service.verify_user_permission(account.user.id, action='delete')
            if err: return err

            account.delete()
            
            if status.HTTP_204_NO_CONTENT:
                return Response(status=status.HTTP_204_NO_CONTENT)

        except Exception as e:
            logger.exception('destroy account error')
            return self._tagged({'error': f'Failed to delete account: {e}'},
                                status.HTTP_500_INTERNAL_SERVER_ERROR)

    # ---------- MY ACCOUNT ----------
    # @action(detail=False, methods=['get'])
    @action(detail=False, methods=['get'], url_path='my_account', url_name='my-account')
    def my_account(self, request):
        try:
            err = self.account_service.verify_user_permission(action='read')
            if err: return err

            account = self.account_service.get_account_by_user(request.user)
            if not account:
                return self._tagged({'error': 'Account not found for current user'},
                                    status.HTTP_404_NOT_FOUND)
            return self._tagged(self.account_service.get_account_data(account))
        except Exception as e:
            logger.exception('my_account error')
            return self._tagged({'error': f'Failed to retrieve account: {e}'},
                                status.HTTP_500_INTERNAL_SERVER_ERROR)