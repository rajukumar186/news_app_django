from django.contrib import admin
from django.conf import settings
from .models import VisitorLog, VideoPost
admin.site.site_header = ""       # Text in the top blue bar
admin.site.site_title = "Admin Portal"                    # Text in the browser tab
admin.site.index_title = "Welcome to the Super Admin Dashboard"
from .models import Promotion
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import format_html
from .models import NewsPost,ContactMessage,IDCard,SiteNotice
from django.contrib import admin, messages
from django.urls import path
from .meta_token_service import refresh_meta_token_in_db
from .models import MetaTokenConfig


@admin.register(MetaTokenConfig)
class MetaTokenConfigAdmin(admin.ModelAdmin):
    list_display = (
        "label",
        "fb_page_id",
        "ig_user_id",
        "expires_at",
        "last_refreshed_at",
        "updated_by",
        "refresh_action_link",
    )
    readonly_fields = ("last_refreshed_at", "updated_by")
    actions = ["refresh_selected_tokens"]

    def _is_superuser(self, request) -> bool:
        return bool(request.user and request.user.is_active and request.user.is_superuser)

    def has_module_permission(self, request):
        return self._is_superuser(request)

    def has_view_permission(self, request, obj=None):
        return self._is_superuser(request)

    def has_add_permission(self, request):
        return self._is_superuser(request)

    def has_change_permission(self, request, obj=None):
        return self._is_superuser(request)

    def has_delete_permission(self, request, obj=None):
        return self._is_superuser(request)

    def get_exclude(self, request, obj=None):
        excluded = list(super().get_exclude(request, obj) or ())
        if settings.META_APP_ID:
            excluded.append("app_id")
        if settings.META_APP_SECRET:
            excluded.append("app_secret")
        return excluded

    @admin.action(description="Refresh Meta Access Token now (Superuser only)")
    def refresh_selected_tokens(self, request, queryset):
        if not self._is_superuser(request):
            self.message_user(request, "Only superusers can refresh Meta tokens.", level=messages.ERROR)
            return

        for obj in queryset:
            try:
                refresh_meta_token_in_db(obj, user=request.user)
                self.message_user(
                    request,
                    f"Refreshed '{obj.label}' successfully. New expiry: {obj.expires_at}",
                    level=messages.SUCCESS,
                )
            except Exception as exc:
                self.message_user(
                    request,
                    f"Failed to refresh '{obj.label}': {exc}",
                    level=messages.ERROR,
                )

    def refresh_action_link(self, obj):
        return format_html(
            '<a class="button" href="{}">Refresh Token</a>',
            f"{obj.pk}/refresh-token/",
        )

    refresh_action_link.short_description = "Token Action"

    def get_urls(self):
        custom_urls = [
            path(
                "<int:object_id>/refresh-token/",
                self.admin_site.admin_view(self.refresh_single_token_view),
                name="meta_token_config_refresh",
            ),
        ]
        return custom_urls + super().get_urls()

    def refresh_single_token_view(self, request, object_id):
        if not self._is_superuser(request):
            self.message_user(request, "Permission denied: superuser required.", level=messages.ERROR)
            return redirect("admin:index")

        obj = get_object_or_404(MetaTokenConfig, pk=object_id)
        if request.method != "POST":
            return render(request, "admin/meta_token_refresh_confirmation.html", {"config": obj})

        try:
            refresh_meta_token_in_db(obj, user=request.user)
            self.message_user(
                request,
                f"Meta token refreshed and saved for '{obj.label}'.",
                level=messages.SUCCESS,
            )
        except Exception as exc:
            self.message_user(request, f"Refresh failed: {exc}", level=messages.ERROR)

        return redirect("admin:main_app_metatokenconfig_changelist")



@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    # Fields to display in the list view
    list_display = ('name', 'email', 'subject','message', 'created_at')
    
    # Add a sidebar filter for subjects and dates
    list_filter = ('subject', 'created_at')
    
    # Add a search bar for names and emails
    search_fields = ('name', 'email', 'message')
    
    # Make the fields read-only if you don't want admins editing messages
    readonly_fields = ('created_at',)

@admin.register(NewsPost)
class NewsPostAdmin(admin.ModelAdmin):
    # Columns to display in the list view
    list_display = ('title', 'category', 'author', 'created_at', 'image_preview')
    
    # Sidebar filters for easier navigation
    list_filter = ('category', 'created_at', 'author')
    
    # Search functionality for headlines and content
    search_fields = ('title', 'content')
    
    # Automatically set the author to the logged-in superuser when creating a post
    def save_model(self, request, obj, form, change):
        if not obj.pk:  # If the post is new
            obj.author = request.user
        super().save_model(request, obj, form, change)

    # Show a small thumbnail of the news image in the list
    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="width: 50px; height: auto; border-radius: 4px;" />', obj.image.url)
        return "No Image"
    
    image_preview.short_description = 'Preview'

@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    # Columns to show in the list view
    list_display = ('business_name', 'plan', 'user', 'created_at', 'is_active')
    
    # Add a sidebar filter for status and plans
    list_filter = ('is_active', 'plan', 'created_at')
    
    # Add a search box for business names and titles
    search_fields = ('business_name', 'promotion_title')
    
    # Allow clicking the checkbox directly in the list view to approve ads
    list_editable = ('is_active',)

    # Display a thumbnail of the ad in the detail view
    readonly_fields = ('preview_image',)

    def preview_image(self, obj):
        if obj.ad_image:
            from django.utils.html import format_html
            return format_html('<img src="{}" style="max-height: 200px;"/>', obj.ad_image.url)
        return "No image uploaded"
    
    preview_image.short_description = "Ad Preview"


# Customize how Visitor Logs appear
@admin.register(VisitorLog)
class VisitorLogAdmin(admin.ModelAdmin):
    # These columns will appear in the admin list view
    list_display = ('ip_address', 'location', 'page_visited', 'timestamp')
    
    # Add a filter sidebar on the right
    list_filter = ('location', 'timestamp')
    
    # Add a search bar for IP addresses
    search_fields = ('ip_address', 'location')
    
    # Order by newest first
    ordering = ('-timestamp',)

# Customize how Video Posts appear
@admin.register(VideoPost)
class VideoPostAdmin(admin.ModelAdmin):
    list_display = ('title', 'uploader_location', 'uploader_ip', 'uploaded_at')
    list_filter = ('uploader_location', 'uploaded_at')
    search_fields = ('title', 'uploader_ip')
    ordering = ('-uploaded_at',)
    
@admin.register(IDCard)
class IDCardAdmin(admin.ModelAdmin):
    list_display = ('employee_id', 'full_name', 'designation', 'email', 'is_approved', 'created_at')
    search_fields = ('full_name', 'employee_id', 'email', 'designation')
    list_filter = ('designation', 'is_approved', 'created_at')
    list_editable = ('is_approved',)
    readonly_fields = ('id', 'qr_code', 'created_at')


@admin.register(SiteNotice) 
class SiteNoticeAdmin(admin.ModelAdmin):
    list_display = ('title', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('title', 'content') 
    list_editable = ('is_active',)
    ordering = ('-created_at',)