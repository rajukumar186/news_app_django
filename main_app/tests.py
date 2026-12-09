from urllib.parse import parse_qs, urlparse
from unittest.mock import Mock, patch

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .meta_token_service import refresh_meta_token_in_db
from .models import MetaTokenConfig
from .utils import send_password_reset_email


class EmailUtilityTests(SimpleTestCase):
    def test_send_password_reset_email_sends_message(self):
        request = RequestFactory().get('/forgot-password/')
        user = User(username='alice', email='alice@example.com')

        with patch('main_app.utils.render_to_string', return_value='<html>reset</html>'), \
             patch('main_app.utils.EmailMultiAlternatives.send') as mock_send, \
             patch('main_app.utils.settings.DEFAULT_FROM_EMAIL', 'support@thepeoplesera.com'):
            send_password_reset_email(request, user)

        mock_send.assert_called_once()


class MetaTokenRefreshTests(TestCase):
    @override_settings(
        META_APP_ID="environment-app-id",
        META_APP_SECRET="environment-app-secret",
        META_ACCESS_TOKEN="environment-seed-token",
    )
    @patch("main_app.meta_token_service.requests.get")
    def test_refresh_prefers_environment_credentials_and_seed_token(self, mock_get):
        token_response = Mock(ok=True)
        token_response.json.return_value = {
            "access_token": "refreshed-user-token",
            "expires_in": 3600,
        }
        accounts_response = Mock(ok=True)
        accounts_response.json.return_value = {"data": []}
        mock_get.side_effect = [token_response, accounts_response]

        config = MetaTokenConfig.objects.create(
            label="Primary",
            app_id="database-app-id",
            app_secret="database-app-secret",
        )

        refreshed, _ = refresh_meta_token_in_db(config)

        self.assertEqual(mock_get.call_args_list[0].kwargs["params"]["client_id"], "environment-app-id")
        self.assertEqual(mock_get.call_args_list[0].kwargs["params"]["client_secret"], "environment-app-secret")
        self.assertEqual(mock_get.call_args_list[0].kwargs["params"]["fb_exchange_token"], "environment-seed-token")
        self.assertEqual(refreshed.app_id, "database-app-id")
        self.assertEqual(refreshed.app_secret, "database-app-secret")
        self.assertEqual(refreshed.meta_access_token, "refreshed-user-token")


class MetaOAuthViewTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser(
            username="meta-admin",
            email="meta-admin@example.com",
            password="test-password",
        )
        self.client.force_login(self.superuser)

    @override_settings(
        META_APP_ID="environment-app-id",
        META_APP_SECRET="environment-app-secret",
        META_OAUTH_REDIRECT_URI="https://example.com/superadmin/meta-token/callback/",
        META_OAUTH_SCOPES="pages_show_list,instagram_basic",
    )
    def test_oauth_start_redirects_with_configured_scopes_and_state(self):
        response = self.client.post(reverse("meta_oauth_start"))

        self.assertEqual(response.status_code, 302)
        query = parse_qs(urlparse(response["Location"]).query)
        self.assertEqual(query["client_id"], ["environment-app-id"])
        self.assertEqual(
            query["redirect_uri"],
            ["https://example.com/superadmin/meta-token/callback/"],
        )
        self.assertEqual(query["scope"], ["pages_show_list,instagram_basic"])
        self.assertEqual(self.client.session["meta_oauth_state"], query["state"][0])

    @override_settings(
        META_APP_ID="environment-app-id",
        META_APP_SECRET="environment-app-secret",
        META_OAUTH_REDIRECT_URI="https://example.com/superadmin/meta-token/callback/",
    )
    @patch("main_app.views.requests.get")
    def test_oauth_callback_exchanges_code_and_saves_page_tokens(self, mock_get):
        oauth_response = Mock(ok=True)
        oauth_response.json.return_value = {"access_token": "short-lived-token"}
        long_lived_response = Mock(ok=True)
        long_lived_response.json.return_value = {
            "access_token": "long-lived-token",
            "expires_in": 3600,
        }
        pages_response = Mock(ok=True)
        pages_response.json.return_value = {
            "data": [{
                "id": "page-123",
                "access_token": "page-token",
                "instagram_business_account": {"id": "ig-123"},
            }]
        }
        mock_get.side_effect = [oauth_response, long_lived_response, pages_response]

        session = self.client.session
        session["meta_oauth_state"] = "expected-state"
        session["meta_oauth_redirect_uri"] = "https://example.com/superadmin/meta-token/callback/"
        session.save()
        response = self.client.get(
            reverse("meta_oauth_callback"),
            {"code": "authorization-code", "state": "expected-state"},
        )

        config = MetaTokenConfig.objects.get()
        self.assertRedirects(response, reverse("custom_admin_dashboard"), fetch_redirect_response=False)
        self.assertEqual(config.meta_access_token, "long-lived-token")
        self.assertEqual(config.fb_page_id, "page-123")
        self.assertEqual(config.fb_page_access_token, "page-token")
        self.assertEqual(config.ig_user_id, "ig-123")
        self.assertEqual(config.app_id, "")
        self.assertEqual(config.app_secret, "")

    @override_settings(
        META_APP_ID="environment-app-id",
        META_APP_SECRET="environment-app-secret",
        META_ACCESS_TOKEN="environment-seed-token",
    )
    @patch("main_app.meta_token_service.requests.get")
    def test_initial_refresh_uses_environment_without_storing_app_credentials(self, mock_get):
        token_response = Mock(ok=True)
        token_response.json.return_value = {
            "access_token": "refreshed-user-token",
            "expires_in": 3600,
        }
        accounts_response = Mock(ok=True)
        accounts_response.json.return_value = {"data": []}
        mock_get.side_effect = [token_response, accounts_response]

        refreshed, created = refresh_meta_token_in_db()

        self.assertTrue(created)
        self.assertEqual(refreshed.app_id, "")
        self.assertEqual(refreshed.app_secret, "")
        self.assertEqual(refreshed.meta_access_token, "refreshed-user-token")
