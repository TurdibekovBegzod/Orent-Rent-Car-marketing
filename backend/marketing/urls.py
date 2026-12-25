from django.urls import path

from . import views

app_name = "marketing"

urlpatterns = [
    path("readiness", views.readiness, name="readiness"),
    path("readiness/check", views.check_readiness, name="readiness-check"),
    path("brands", views.brands, name="brands"),
    path("brands/check", views.check_brand, name="brands-check"),
    path("brands/try", views.try_brand, name="brands-try"),
    path("brands/save", views.save_brand, name="brands-save"),
    path("brands/remove", views.remove_brand, name="brands-remove"),
    path("app", views.app, name="app"),
    path("app/save", views.save_app, name="app-save"),
    path("app/check", views.check_app, name="app-check"),
    path("app/connect", views.connect_app, name="app-connect"),
    path("analytics", views.analytics_page, name="analytics"),
    path("analytics/period", views.analytics_period, name="analytics-period"),
    path("analytics/refresh", views.refresh_analytics, name="analytics-refresh"),
    path("analytics/compare", views.compare_analytics, name="analytics-compare"),
    path("guide", views.guide_page, name="guide"),
    path("guide/section", views.guide_section, name="guide-section"),
    path("guide/save", views.save_guide, name="guide-save"),
    path("guide/status", views.guide_status, name="guide-status"),
    path("guide/remove", views.remove_guide, name="guide-remove"),
    path("guide/extract", views.extract_guide, name="guide-extract"),
    path("telegram", views.telegram_bot, name="telegram"),
    path("telegram/connect", views.connect_telegram, name="telegram-connect"),
    path("openrouter", views.openrouter_page, name="openrouter"),
    path("openrouter/models", views.openrouter_models, name="openrouter-models"),
    path("openrouter/save", views.save_openrouter, name="openrouter-save"),
    path("openrouter/check", views.check_openrouter, name="openrouter-check"),
    path("openrouter/remove", views.remove_openrouter, name="openrouter-remove"),
    path("bitrix", views.bitrix_page, name="bitrix"),
    path("bitrix/save", views.save_bitrix, name="bitrix-save"),
    path("bitrix/check", views.check_bitrix, name="bitrix-check"),
    path("bitrix/remove", views.remove_bitrix, name="bitrix-remove"),
    path("telegram/save", views.save_telegram, name="telegram-save"),
    path("telegram/check", views.check_telegram, name="telegram-check"),
    path("telegram/remove", views.remove_telegram, name="telegram-remove"),
]
