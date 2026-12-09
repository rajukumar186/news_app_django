"""
URL configuration for my_project project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path,reverse_lazy
from main_app import views
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from django.urls import include, path, re_path
from django.views.static import serve
from main_app.views import (
    ajax_verify_otp,
    custom_super_admin_dashboard,
    dynamic_model_list,
    dynamic_model_create,
    dynamic_model_edit,
    dynamic_model_delete,
    ajax_send_otp,
)
from main_app.pwa import service_worker, web_manifest


urlpatterns = [ 
    path('manifest.webmanifest', web_manifest, name='pwa_manifest'),
    path('service-worker.js', service_worker, name='service_worker'),
    path("publish/", views.publish_view, name="publish"),
  
    path('toggle-theme/', views.toggle_theme, name='toggle_theme'),
    path('superadmin/', views.superadmin_dashboard, name='superadmin'),
    path('profile/', views.profile_view, name='profile'),
    path('promotion/', views.create_promotion, name='promotion'),
    path('news/', views.create_news, name='news'),
    path('stocks/', views.stocks_view, name='stocks'),

    path('', views.home, name='home'),
    path('contact/', views.contact, name='contact'),
    path('contact/send-otp/', ajax_send_otp, name='ajax_send_otp'),
    path('contact/verify-otp/', ajax_verify_otp, name='ajax_verify_otp'),
    path('about/', views.about, name='about'),
    path('weather/', views.weather_view, name='weather'),
    path('fullnews/<slug:slug>/', views.news_detail, name='news_detail'),
    path('set-password/<str:uidb64>/<str:token>/', views.set_password_confirm,  name='set_password_confirm'),
    path('get_news/', views.get_trending_news, name='get_news'),

    #authentication and password reset 
    path('login/', views.AjaxLoginView.as_view(), name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('logout/', views.custom_logout_view, name='logout'), 

    path('forgot-password/', views.password_reset_request, name='password_reset_new'),  
    path('forgot-password/done/', 
    auth_views.PasswordResetDoneView.as_view(template_name='user/password_reset_done.html'), 
    name='password_reset_done'),  
    path('reset/<uidb64>/<token>/', 
    auth_views.PasswordResetConfirmView.as_view(template_name="user/password_reset_confirm.html"), 
    name='password_reset_confirm'), 
    path('password-reset-complete/',
    auth_views.PasswordResetCompleteView.as_view(template_name='user/password_reset_complete.html'),
    name='password_reset_complete'),  

    path('generate/', views.create_id_card, name='create_id_card'),
    path('card/<uuid:card_id>/', views.view_id_card, name='view_id_card'),
    path('card/<uuid:card_id>/approve/', views.approve_id_card, name='approve_id_card'),
    path('card/<uuid:card_id>/reject/', views.reject_id_card, name='reject_id_card'),
    path('verify/<uuid:card_id>/', views.verify_id_card, name='verify_id_card'), 
    path('log/', views.log_view, name='log'),
    
    path('health/', views.health_check, name='health_check'),
    path("admin/", admin.site.urls),
    path('chat/', include('chat.urls')),
    path('faq/', views.faq_view, name='faq'),
    path('user-manual/', views.user_manual_view, name='user_manual'),
    # super admin dashboard and dynamic model management
    path('secure-portal/dashboard/', custom_super_admin_dashboard, name='custom_admin_dashboard'),
    path("superadmin/meta-token/", views.superuser_meta_token_view, name="superuser_meta_token"),
    path("superadmin/meta-token/connect/", views.start_meta_oauth, name="meta_oauth_start"),
    path("superadmin/meta-token/callback/", views.meta_oauth_callback, name="meta_oauth_callback"),
        
    path('secure-portal/<str:model_name>/', dynamic_model_list, name='dynamic_model_list'),
    path('secure-portal/<str:model_name>/add/', dynamic_model_create, name='dynamic_model_create'),
    path('secure-portal/<str:model_name>/edit/<str:pk>/', dynamic_model_edit, name='dynamic_model_edit'),
    path('secure-portal/<str:model_name>/delete/<str:pk>/', dynamic_model_delete, name='dynamic_model_delete'),

    # API endpoints for admin notifications and replies
    path('api/admin/notifications/',views.api_admin_notifications, name='admin_notifications',),
    path('api/admin/send-reply/',   views.api_admin_send_reply,  name='admin_send_reply',),
 
    path('api/stock-live/', views.stock_live_api, name='stock_live_api'),
    path('api/top-movers/', views.get_top_movers_api, name='get_top_movers_api'),
]

if settings.DEBUG:
  urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# 2. Force handling for production on Render (DEBUG = False)
else:
  urlpatterns += [
      re_path(
          r'^media/(?P<path>.*)$',
          serve,
          {'document_root': settings.MEDIA_ROOT},
      ),
  ]


 
handler400 = 'main_app.views.custom_bad_request_view'
handler403 = 'main_app.views.custom_permission_denied_view'
handler404 = 'main_app.views.custom_404_view'
handler500 = 'main_app.views.custom_500_view'
 