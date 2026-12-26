from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from django.views.decorators.http import require_GET

from marketing import views as marketing_views
from panel.urls import auth_urlpatterns

admin.site.site_header = "Orient Rent Car — boshqaruv paneli"
admin.site.site_title = "Orient Rent Car admin"
admin.site.index_title = "Boshqaruv"


@require_GET
def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/instagram/", include("instagram.urls")),
    path("api/auth/", include((auth_urlpatterns, "auth"))),
    path("api/marketing/", include("marketing.urls")),
    path("api/seller/", include("instagram.desk_urls")),
    # Bot users: who wrote to the firm's Telegram bot (marketing/telegram.py people_page)
    path("api/people", marketing_views.bot_users, name="people"),
    path("api/people/conversation", marketing_views.bot_user_conversation, name="people-conversation"),
    # the firm's Telegram bot's messages (Telegram calls it with the webhook's secret: marketing/telegram.py receive)
    path("api/telegram/webhook/", marketing_views.telegram_webhook, name="telegram-webhook"),
    # the bot run by Hermes (marketing/hermes.py): its plugin asks who has access and hands over the conversation
    path("api/hermes/message", marketing_views.hermes_message, name="hermes-message"),
    path("api/hermes/answer", marketing_views.hermes_answer, name="hermes-answer"),
    path("api/hermes/bot", marketing_views.hermes_bot, name="hermes-bot"),
    path("api/hermes/idle", marketing_views.hermes_idle, name="hermes-idle"),
    path("api/hermes/funnel", marketing_views.hermes_funnel, name="hermes-funnel"),
    path("api/hermes/competitors", marketing_views.hermes_competitors, name="hermes-competitors"),
    path("api/hermes/compare/next", marketing_views.hermes_compare_next, name="hermes-compare-next"),
    path("api/hermes/compare/save", marketing_views.hermes_compare_save, name="hermes-compare-save"),
    # the firm's own Telegram account through Hermes' support bridge (instagram/tga.py): Marketing → Messages
    path("api/hermes/tga/outbox", marketing_views.hermes_tga_outbox, name="hermes-tga-outbox"),
    path("api/hermes/tga/ig_next", marketing_views.hermes_tga_outbox, {"name": "ig_next"}, name="hermes-ig-next"),
    re_path(r"^api/hermes/tga/(?P<action>message|begin|lead|tool|memory|answer|staff|sent|ig_take|ig_answer)$", marketing_views.hermes_tga, name="hermes-tga"),
    re_path(r"^api/people/(?P<action>\w+)$", marketing_views.bot_users_action, name="people-action"),
    # the panel was at /panel/ before it became the home page: old links and bookmarks still arrive
    path("panel/", RedirectView.as_view(url=f"{settings.PANEL_PREFIX}/", query_string=True, permanent=True)),
    path("panel/login/", RedirectView.as_view(url=f"{settings.PANEL_PREFIX}/login/", query_string=True, permanent=True)),
    # the panel: the home page (/) and its sign-in page (/login/). /privacy and /data-deletion are nginx's static pages.
    path("", include("panel.urls")),
]
