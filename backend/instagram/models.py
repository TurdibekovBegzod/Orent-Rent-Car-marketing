from django.db import models

from marketing.models import Sealed


class WebhookEvent(models.Model):
    """Meta'dan kelgan har bir webhook so'rovi (xom holatda). Nosozliklarni tekshirish va qayta ishlash uchun."""

    class Status(models.TextChoices):
        RECEIVED = "received", "Qabul qilindi"
        PROCESSED = "processed", "Qayta ishlandi"
        FAILED = "failed", "Xato"

    received_at = models.DateTimeField("qabul qilingan vaqt", auto_now_add=True, db_index=True)
    object_type = models.CharField("obyekt turi", max_length=32, blank=True)
    payload = models.JSONField("ma'lumot (JSON)")
    status = models.CharField(
        "holat", max_length=16, choices=Status.choices, default=Status.RECEIVED, db_index=True
    )
    error = models.TextField("xato matni", blank=True)
    processed_at = models.DateTimeField("qayta ishlangan vaqt", null=True, blank=True)

    class Meta:
        ordering = ["-received_at"]
        verbose_name = "webhook hodisasi"
        verbose_name_plural = "webhook hodisalari"

    def __str__(self) -> str:
        return f"{self.object_type or 'event'} #{self.pk} ({self.get_status_display()})"


class Contact(models.Model):
    """Instagram Direct orqali yoki firmaning o'z Telegram akkauntiga (channel "tga", instagram/tga.py) yozgan odam.
    Telegram'dagisining igsid'i "tga:<Telegram user id>"."""

    class Status(models.TextChoices):
        NEW = "new", "Yangi"
        IN_PROGRESS = "in_progress", "Jarayonda"
        CLIENT = "client", "Mijoz"
        CLOSED = "closed", "Yopilgan"

    IG, TGA = "ig", "tga"

    channel = models.CharField("kanal", max_length=4, default=IG, db_index=True,
                               choices=[(IG, "Instagram"), (TGA, "Telegram akkaunt")])
    igsid = models.CharField("Instagram ID (IGSID)", max_length=64, unique=True)
    username = models.CharField("Instagram username", max_length=64, blank=True)
    name = models.CharField("ism", max_length=128, blank=True)
    phone = models.CharField("telefon", max_length=32, blank=True)
    status = models.CharField(
        "holat", max_length=16, choices=Status.choices, default=Status.NEW, db_index=True
    )
    notes = models.TextField("izohlar", blank=True)

    source_ad_id = models.CharField("reklama ID (birinchi)", max_length=64, blank=True, db_index=True)
    source_referral = models.JSONField("reklama ma'lumoti (referral)", null=True, blank=True)

    first_seen_at = models.DateTimeField("birinchi murojaat", auto_now_add=True)
    last_message_at = models.DateTimeField("oxirgi xabar", null=True, blank=True, db_index=True)
    last_inbound_at = models.DateTimeField(
        "oxirgi kiruvchi xabar",
        null=True,
        blank=True,
        help_text="Meta qoidasiga ko'ra javob odatda shu vaqtdan 24 soat ichida yuboriladi.",
    )

    bot_upto = models.BigIntegerField(
        "javob berilgan xabar", null=True, blank=True,
        help_text="Sotuvchi javob bergan (yoki javob berayotgan) oxirgi kiruvchi xabar ID'si (instagram/ig_ai.py).",
    )
    heat = models.CharField(
        "qiziqish darajasi", max_length=4, blank=True,
        choices=[("cold", "Sovuq"), ("warm", "Iliq"), ("hot", "Issiq")],
        help_text="AI har javobdan oldin lid kartasidan belgilaydi (instagram/tga_lead.py heat). Bo'sh: belgilanmagan.",
    )
    profile_at = models.DateTimeField(
        "profil so'ralgan", null=True, blank=True,
        help_text="@username va ism Meta'dan oxirgi marta so'ralgan vaqt (instagram/desk.py fill_profile).",
    )
    released_at = models.DateTimeField(
        "sotuvchiga qaytarilgan", null=True, blank=True,
        help_text="Xodim «Sotuvchiga qaytarish»ni bosgan vaqt: undan oldin xodim yozgan xabarlar AI'ni endi jim "
                  "turg'izmaydi (instagram/seller.py silent_until).",
    )

    class Meta:
        ordering = ["-last_message_at", "-first_seen_at"]
        verbose_name = "mijoz (Instagram)"
        verbose_name_plural = "mijozlar (Instagram)"

    def __str__(self) -> str:
        if self.username:
            return f"@{self.username}"
        return self.name or self.igsid


class Message(models.Model):
    """Direct'dagi bitta xabar: kiruvchi (mijozdan) yoki chiquvchi (bizdan, echo)."""

    class Direction(models.TextChoices):
        INBOUND = "in", "Kiruvchi"
        OUTBOUND = "out", "Chiquvchi"

    contact = models.ForeignKey(
        Contact, on_delete=models.CASCADE, related_name="messages", verbose_name="mijoz"
    )
    account_id = models.CharField("biznes akkaunt ID", max_length=64, blank=True)
    mid = models.CharField("xabar ID (mid)", max_length=512, unique=True, null=True, blank=True)
    direction = models.CharField("yo'nalish", max_length=3, choices=Direction.choices, db_index=True)
    kind = models.CharField(
        "qayerdan", max_length=16, default="dm", db_index=True,
        choices=[("dm", "Direct"), ("comment", "Post ostidagi izoh"), ("comment_reply", "Izohga ochiq javob")],
        help_text="dm: Direct xabari. comment: mijozning post ostidagi izohi (mid: c:<izoh ID>). comment_reply: "
                  "biznesning izohga ochiq javobi.",
    )
    text = models.TextField("matn", blank=True)
    attachments = models.JSONField("ilovalar", default=list, blank=True)
    reply_to_mid = models.CharField("javob berilgan xabar (mid)", max_length=512, blank=True)
    ad_id = models.CharField("reklama ID", max_length=64, blank=True, db_index=True)
    referral = models.JSONField("reklama ma'lumoti (referral)", null=True, blank=True)
    is_deleted = models.BooleanField("o'chirilgan (unsend)", default=False)

    sent_at = models.DateTimeField("yuborilgan vaqt", db_index=True)
    created_at = models.DateTimeField("saqlangan vaqt", auto_now_add=True)
    event = models.ForeignKey(
        WebhookEvent,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="messages",
        verbose_name="webhook hodisasi",
    )
    raw = models.JSONField("xom ma'lumot", default=dict, blank=True)
    error = models.CharField(
        "yuborilmadi (sabab)", max_length=300, blank=True,
        help_text="Bo'sh: yuborilgan. Aks holda Meta yoki server aytgan sabab (masalan ig_refused: ...).",
    )

    class Meta:
        ordering = ["sent_at"]
        verbose_name = "xabar"
        verbose_name_plural = "xabarlar"

    def __str__(self) -> str:
        preview = (self.text or "").strip().replace("\n", " ")
        if not preview:
            preview = "[ilova]" if self.attachments else "[bo'sh]"
        return preview[:60]


class TgaCard(Sealed):
    """The lead card of a conversation the AI answers, on either channel (instagram/tga_lead.py), sealed: {card, told: what
    the managers were already told of, told_at}."""

    contact = models.OneToOneField(Contact, on_delete=models.CASCADE, related_name="tga_card", verbose_name="mijoz")
    updated_at = models.DateTimeField("yangilangan", auto_now=True)

    class Meta:
        verbose_name = "Telegram lid kartasi"
        verbose_name_plural = "Telegram lid kartalari"

    def __str__(self) -> str:
        return f"Karta #{self.pk}"


class ChatMemory(Sealed):
    """What the AI keeps of a long conversation (instagram/tga_lead.py memory), sealed: {text: the notes — only the
    details worth keeping —, upto: the last message they cover, rounds: how many times they were rewritten}. Every
    ROUND messages the AI rewrites them and starts on a clean transcript with the notes and the last messages."""

    contact = models.OneToOneField(Contact, on_delete=models.CASCADE, related_name="memory", verbose_name="mijoz")
    updated_at = models.DateTimeField("yangilangan", auto_now=True)

    class Meta:
        verbose_name = "Suhbat eslatmasi"
        verbose_name_plural = "Suhbat eslatmalari"

    def __str__(self) -> str:
        return f"Eslatma #{self.pk}"


class BitrixDeal(models.Model):
    """A new lead on its way to Bitrix24 (instagram/bitrix_leads.py): a form's or a conversation's, one deal each."""

    WAITING, SENT, FAILED = "waiting", "sent", "failed"

    lead = models.OneToOneField("Lead", on_delete=models.CASCADE, null=True, blank=True, related_name="bitrix_deal")
    contact = models.OneToOneField(Contact, on_delete=models.CASCADE, null=True, blank=True, related_name="bitrix_deal")
    status = models.CharField("holati", max_length=8, default=WAITING, db_index=True,
                              choices=[(WAITING, "Navbatda"), (SENT, "Yozildi"), (FAILED, "Yozilmadi")])
    due_at = models.DateTimeField("qachon yuboriladi", db_index=True)
    tries = models.PositiveSmallIntegerField("urinishlar", default=0)
    error = models.CharField("xato", max_length=300, blank=True)
    deal_id = models.BigIntegerField("Bitrix24 bitim ID", null=True, blank=True)
    home = models.CharField("ochilgan ustuni (voronka:bosqich)", max_length=80, blank=True)
    stage = models.CharField("hozirgi ustuni (voronka:bosqich)", max_length=80, blank=True)
    closed = models.BooleanField("bitim yopilgan (yoki o'chirilgan)", default=False)
    noted_upto = models.BigIntegerField("bitimga yozilgan oxirgi kiruvchi xabar ID'si", null=True, blank=True)
    sent_at = models.DateTimeField("yozilgan", null=True, blank=True)
    created_at = models.DateTimeField("navbatga qo'yilgan", auto_now_add=True)
    updated_at = models.DateTimeField("yangilangan", auto_now=True)

    class Meta:
        verbose_name = "Bitrix24 bitimi"
        verbose_name_plural = "Bitrix24 bitimlari"

    def __str__(self) -> str:
        return f"Bitrix24 #{self.pk} ({self.status})"


class SellerState(models.Model):
    """Marketing → Messages → Channels and testing (instagram/seller.py): each channel's switch and test mode,
    and the wait before an answer. One row."""

    ig_on = models.BooleanField("Instagram'da javob yoqilgan", default=False)
    ig_by = models.CharField("kim yoqgan/o'chirgan", max_length=150, blank=True)
    ig_at = models.DateTimeField("qachon", null=True, blank=True)
    testing = models.BooleanField("sinov rejimi (Instagram)", default=False)
    tga_testing = models.BooleanField("sinov rejimi (Telegram akkaunt)", default=False)
    testing_by = models.CharField("kim yoqgan/o'chirgan", max_length=150, blank=True)
    testing_at = models.DateTimeField("qachon", null=True, blank=True)
    wait_seconds = models.PositiveSmallIntegerField("javobdan oldin kutish (soniya)", default=5)
    tga_on = models.BooleanField("Telegram akkauntda AI javob yoqilgan", default=False)
    tga_by = models.CharField("kim yoqgan/o'chirgan", max_length=150, blank=True)
    tga_at = models.DateTimeField("qachon", null=True, blank=True)
    tga_account = models.JSONField("Telegram akkaunt (ko'prik aytgani)", default=dict, blank=True)
    tga_seen_at = models.DateTimeField("ko'prik oxirgi marta murojaat qilgan", null=True, blank=True)
    ig_seen_at = models.DateTimeField("Instagram ko'prigi oxirgi marta murojaat qilgan", null=True, blank=True)
    ig_next_send = models.DateTimeField("Instagram'ga keyingi AI xabari shu vaqtdan", null=True, blank=True)
    ig_limited = models.JSONField("Meta cheklovi: {reason, until}", default=dict, blank=True)
    lead_notify = models.JSONField("lid xabarlari kimga: {who, by, at}", default=dict, blank=True)
    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        verbose_name = "sotuvchi sozlamasi"
        verbose_name_plural = "sotuvchi sozlamalari"

    def __str__(self) -> str:
        return "sotuvchi sozlamalari"


class SellerTester(models.Model):
    """A tester of test mode: an Instagram @username (lower case, no @) or Instagram id."""

    scope = models.CharField("kanal", max_length=10, default="instagram")
    who = models.CharField("@username yoki ID", max_length=64)
    by = models.CharField("kim qo'shgan", max_length=150, blank=True)
    at = models.DateTimeField("qo'shilgan", auto_now_add=True)

    class Meta:
        verbose_name = "sinovchi"
        verbose_name_plural = "sinovchilar"
        constraints = [models.UniqueConstraint(fields=["scope", "who"], name="seller_tester_once")]

    def __str__(self) -> str:
        return f"{self.scope}:{self.who}"


class SellerSkipped(models.Model):
    """Someone the seller never answers (Messages → Channels and testing): a colleague's own account, say. Their
    Telegram or Instagram @username (lower case, no @) or id. Their messages are kept and staff answer them."""

    scope = models.CharField("kanal", max_length=10, default="instagram")
    who = models.CharField("@username yoki ID", max_length=64)
    by = models.CharField("kim qo'shgan", max_length=150, blank=True)
    at = models.DateTimeField("qo'shilgan", auto_now_add=True)

    class Meta:
        verbose_name = "AI javob bermaydigan odam"
        verbose_name_plural = "AI javob bermaydigan odamlar"
        constraints = [models.UniqueConstraint(fields=["scope", "who"], name="seller_skipped_once")]

    def __str__(self) -> str:
        return f"{self.scope}:{self.who}"


class OutFile(models.Model):
    """A file sent to a customer from the panel (instagram/files.py): Meta fetches it by its unguessable address."""

    token = models.CharField("manzil kaliti", max_length=64, unique=True)
    name = models.CharField("nomi", max_length=100)
    mime = models.CharField("turi", max_length=80)
    size = models.PositiveIntegerField("hajmi (bayt)")
    data = models.BinaryField("fayl")
    created_at = models.DateTimeField("yuklangan", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "yuborilgan fayl"
        verbose_name_plural = "yuborilgan fayllar"

    def __str__(self) -> str:
        return self.name


class Lead(Sealed):
    """A Meta lead form's entry (instagram/leads.py): who it is and what they answered sealed ({name, phone, email,
    answers: [{key, label, value}]}); the form, the ad and how staff handled it plain."""

    class Status(models.TextChoices):
        NEW = "new", "Yangi"
        IN_PROGRESS = "in_progress", "Ishlanmoqda"
        DONE = "done", "Bajarildi"
        CANCELLED = "cancelled", "Bekor qilindi"

    leadgen_id = models.CharField("Meta lid ID", max_length=64, unique=True)
    form_id = models.CharField("forma ID", max_length=64, blank=True, db_index=True)
    form_name = models.CharField("forma", max_length=200, blank=True)
    ad_id = models.CharField("reklama ID", max_length=64, blank=True)
    ad_name = models.CharField("reklama", max_length=200, blank=True)
    adset_name = models.CharField("reklama to'plami", max_length=200, blank=True)
    campaign_name = models.CharField("kampaniya", max_length=200, blank=True)
    organic = models.BooleanField("reklamasiz (organik)", default=False)
    platform = models.CharField("platforma", max_length=20, blank=True)
    page_id = models.CharField("Facebook sahifa ID", max_length=64, blank=True)
    brand = models.CharField("brend", max_length=100, blank=True)
    link = models.URLField("reklama havolasi", max_length=500, blank=True)
    created_at = models.DateTimeField("to'ldirilgan", db_index=True)
    received_at = models.DateTimeField("olingan", auto_now_add=True)
    status = models.CharField("holati", max_length=12, choices=Status.choices, default=Status.NEW, db_index=True)
    handled_by = models.CharField("kim o'zgartirgan", max_length=150, blank=True)
    handled_at = models.DateTimeField("qachon", null=True, blank=True)

    class Meta:
        verbose_name = "lid"
        verbose_name_plural = "lidlar"
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return f"Lid #{self.pk} ({self.form_name or self.form_id})"
