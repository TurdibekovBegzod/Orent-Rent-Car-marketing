import json

from django.contrib import admin, messages
from django.db.models import Count
from django.utils.html import format_html

from .models import Contact, Message, WebhookEvent
from .services import process_event, purge_contact


def _pretty_json(value) -> str:
    if value in (None, "", [], {}):
        return "—"
    text = json.dumps(value, indent=2, ensure_ascii=False)
    return format_html('<pre style="white-space:pre-wrap;max-width:900px;margin:0">{}</pre>', text)


def _short(text: str, limit: int = 80) -> str:
    text = (text or "").strip().replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    can_delete = False
    show_change_link = True
    ordering = ["-sent_at"]
    fields = ("sent_at", "direction", "text_preview", "attachments_count", "ad_id", "is_deleted")
    readonly_fields = fields

    @admin.display(description="matn")
    def text_preview(self, obj):
        return _short(obj.text, 120) or ("[ilova]" if obj.attachments else "—")

    @admin.display(description="ilovalar")
    def attachments_count(self, obj):
        return len(obj.attachments or [])

    def has_add_permission(self, request, obj=None):
        return False


class HasAdFilter(admin.SimpleListFilter):
    title = "reklamadan kelgan"
    parameter_name = "from_ad"

    def lookups(self, request, model_admin):
        return [("yes", "Ha"), ("no", "Yo'q")]

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.exclude(source_ad_id="")
        if self.value() == "no":
            return queryset.filter(source_ad_id="")
        return queryset


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "status",
        "phone",
        "message_count",
        "last_message_at",
        "source_ad_id",
        "first_seen_at",
    )
    list_display_links = ("__str__",)
    list_editable = ("status",)
    list_filter = ("status", HasAdFilter, "first_seen_at")
    search_fields = ("igsid", "username", "name", "phone", "notes")
    date_hierarchy = "first_seen_at"
    readonly_fields = (
        "igsid",
        "first_seen_at",
        "last_message_at",
        "last_inbound_at",
        "source_ad_id",
        "source_referral_pretty",
    )
    fieldsets = (
        (None, {"fields": ("igsid", "username", "name", "phone", "status", "notes")}),
        ("Vaqtlar", {"fields": ("first_seen_at", "last_message_at", "last_inbound_at")}),
        ("Reklama manbasi", {"fields": ("source_ad_id", "source_referral_pretty"), "classes": ("collapse",)}),
    )
    inlines = [MessageInline]
    actions = ["purge_selected"]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_message_count=Count("messages"))

    @admin.display(description="xabarlar", ordering="_message_count")
    def message_count(self, obj):
        return obj._message_count

    @admin.display(description="reklama ma'lumoti")
    def source_referral_pretty(self, obj):
        return _pretty_json(obj.source_referral)

    @admin.action(description="Ma'lumotlarini butunlay o'chirish (data deletion so'rovi)")
    def purge_selected(self, request, queryset):
        total_contacts = total_messages = total_events = 0
        for contact in queryset:
            result = purge_contact(contact)
            total_contacts += 1
            total_messages += result["messages"]
            total_events += result["events"]
        self.message_user(
            request,
            f"{total_contacts} ta mijoz, {total_messages} ta xabar va {total_events} ta webhook hodisasi o'chirildi.",
            messages.SUCCESS,
        )

    def has_add_permission(self, request):
        return False


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("sent_at", "contact", "direction", "text_preview", "attachments_count", "ad_id", "is_deleted")
    list_filter = ("direction", "is_deleted", "sent_at")
    search_fields = ("text", "mid", "contact__igsid", "contact__username", "contact__name")
    date_hierarchy = "sent_at"
    list_select_related = ("contact",)
    readonly_fields = (
        "contact",
        "direction",
        "text",
        "attachments_pretty",
        "reply_to_mid",
        "ad_id",
        "referral_pretty",
        "is_deleted",
        "sent_at",
        "created_at",
        "account_id",
        "mid",
        "event",
        "raw_pretty",
    )
    exclude = ("attachments", "referral", "raw")

    @admin.display(description="matn")
    def text_preview(self, obj):
        return _short(obj.text) or ("[ilova]" if obj.attachments else "—")

    @admin.display(description="ilovalar")
    def attachments_count(self, obj):
        return len(obj.attachments or [])

    @admin.display(description="ilovalar")
    def attachments_pretty(self, obj):
        return _pretty_json(obj.attachments)

    @admin.display(description="reklama ma'lumoti")
    def referral_pretty(self, obj):
        return _pretty_json(obj.referral)

    @admin.display(description="xom ma'lumot")
    def raw_pretty(self, obj):
        return _pretty_json(obj.raw)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ("received_at", "object_type", "status", "error_preview")
    list_filter = ("status", "object_type", "received_at")
    date_hierarchy = "received_at"
    readonly_fields = ("received_at", "object_type", "status", "processed_at", "error", "payload_pretty")
    exclude = ("payload",)
    actions = ["reprocess_selected"]

    @admin.display(description="xato")
    def error_preview(self, obj):
        return _short(obj.error) or "—"

    @admin.display(description="ma'lumot (JSON)")
    def payload_pretty(self, obj):
        return _pretty_json(obj.payload)

    @admin.action(description="Qayta ishlash")
    def reprocess_selected(self, request, queryset):
        ok = failed = 0
        for event in queryset:
            if process_event(event):
                ok += 1
            else:
                failed += 1
        level = messages.SUCCESS if not failed else messages.WARNING
        self.message_user(request, f"Qayta ishlandi: {ok} ta, xato: {failed} ta.", level)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
