"""/api/seller/*: Marketing → Messages (desk.py)."""

from django.urls import path, re_path

from . import desk, files

app_name = "seller"

urlpatterns = [
    path("overview", desk.overview, name="overview"),
    path("conversations", desk.conversations, name="conversations"),
    path("conversations/<int:pk>", desk.conversation, name="conversation"),
    path("conversations/<int:pk>/send", desk.send, name="send"),
    path("conversations/<int:pk>/file", desk.send_file, name="file"),
    path("conversations/<int:pk>/picture", desk.send_file, name="picture"),
    path("out/<str:token>", files.out_file, name="out-file"),
    path("media/<int:pk>/<int:n>", desk.media, name="media"),
    path("post/<int:pk>", desk.post, name="post"),
    path("orders", desk.orders, name="orders"),
    path("orders/<int:pk>/status", desk.order_status, name="order-status"),
    path("lead-notify", desk.lead_notify, name="lead-notify"),
    path("lead-notify/set", desk.lead_notify_set, name="lead-notify-set"),
    path("lead-notify/test", desk.lead_notify_test, name="lead-notify-test"),
    path("ai", desk.ai_switch, name="ai"),
    path("testing", desk.testing_switch, name="testing"),
    path("testers", desk.tester_add, name="testers"),
    path("testers/<int:pk>/remove", desk.tester_remove, name="tester-remove"),
    path("skipped", desk.skipped_add, name="skipped"),
    path("skipped/<int:pk>/remove", desk.skipped_remove, name="skipped-remove"),
    path("reply-delay", desk.reply_delay, name="reply-delay"),
    path("conversations/<int:pk>/release", desk.release, name="release"),
    re_path(r"^conversations/\d+/(?:take|stage)$", desk.not_here, name="not-here"),
]
