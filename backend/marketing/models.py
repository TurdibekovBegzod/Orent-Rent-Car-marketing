"""What the marketing pages keep, every row sealed (vault.py): only a key and the times are plain."""

from typing import Any

from django.db import models

from . import vault


class Sealed(models.Model):
    """A row whose content is one sealed JSON value: `data` opens it (None when it does not open), and sets it."""

    sealed = models.TextField("shifrlangan ma'lumot")

    class Meta:
        abstract = True

    @property
    def data(self) -> Any:
        return vault.unseal_json(self.sealed, f"{type(self).__name__} #{self.pk}")

    @data.setter
    def data(self, value: Any) -> None:
        self.sealed = vault.seal_json(value)


class ReadinessReport(Sealed):
    """Marketing → Connections' last check with Meta: states, ids and Meta's words, never a token."""

    checked_at = models.DateTimeField("tekshirilgan vaqt", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "ulanish tekshiruvi"
        verbose_name_plural = "ulanish tekshiruvlari"
        ordering = ["-checked_at"]

    def __str__(self) -> str:
        return f"Tekshiruv {self.checked_at:%Y-%m-%d %H:%M}"


class SavedBrand(Sealed):
    """A brand added on Marketing → Connections → Brands: its name, Instagram, page, ad account and Business IDs,
    competitors, the AI seller's switch, its token's type and its token — all in the sealed value. The key is random
    (b + 8 hex digits): it says nothing of the brand."""

    key = models.SlugField("kalit", max_length=40, unique=True)
    created_at = models.DateTimeField("qo'shilgan", auto_now_add=True)
    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        verbose_name = "brend"
        verbose_name_plural = "brendlar"
        ordering = ["created_at", "pk"]

    def __str__(self) -> str:
        return self.key


class AppKey(models.Model):
    """One of the Meta app's keys entered on Marketing → Connections → Meta app (META_APP_ID, META_APP_SECRET,
    META_VERIFY_TOKEN): its name plain, its value sealed."""

    name = models.CharField("nomi", max_length=40, unique=True)
    sealed = models.TextField("shifrlangan qiymat")
    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        verbose_name = "Meta ilovasi kaliti"
        verbose_name_plural = "Meta ilovasi kalitlari"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class AnalyticsSnapshot(Sealed):
    """Marketing → Analytics: what Meta told of one brand the last time it was read (analytics.py) — its numbers,
    posts, reels, audience and campaigns, all in the sealed value. `sealed` is empty until the first read is done."""

    key = models.SlugField("brend kaliti", max_length=40, unique=True)
    read_at = models.DateTimeField("o'qilgan vaqt", null=True, blank=True)
    reading_at = models.DateTimeField("o'qish boshlangan", null=True, blank=True)

    class Meta:
        verbose_name = "analitika"
        verbose_name_plural = "analitika"
        ordering = ["key"]

    def __str__(self) -> str:
        return f"Analitika {self.key}"


class CompetitorComparison(Sealed):
    """Marketing → Analytics' "we and them" of one brand (compare.py): the topics of its own and its competitors'
    posts, made by the agent team. When it was asked for, taken, tried and made are plain; `error` is the last try's."""

    key = models.SlugField("brend kaliti", max_length=40, unique=True)
    asked_at = models.DateTimeField("so'ralgan", null=True, blank=True)
    taken_at = models.DateTimeField("ishga olingan", null=True, blank=True)
    tried_at = models.DateTimeField("oxirgi urinish", null=True, blank=True)
    made_at = models.DateTimeField("tayyor bo'lgan", null=True, blank=True)
    error = models.CharField("xato", max_length=200, blank=True)

    class Meta:
        verbose_name = "raqobatchilar bilan solishtirish"
        verbose_name_plural = "raqobatchilar bilan solishtirish"
        ordering = ["key"]

    def __str__(self) -> str:
        return f"Solishtirish {self.key}"


class TelegramBot(Sealed):
    """Marketing → Connections → Telegram bot (telegram.py): the firm's bot — its token from @BotFather and what
    Telegram said of it (name, @username, id, webhook) — all in the sealed value. One row at most."""

    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        verbose_name = "Telegram bot"
        verbose_name_plural = "Telegram bot"

    def __str__(self) -> str:
        return "Telegram bot"


class GuideRule(Sealed):
    """Marketing → Guide (guide.py): one rule of the AI seller's guide — its title, the line of what it is about and its
    text in the sealed value. The name is random (r + 10 hex digits); the place in the list and the switch are plain."""

    name = models.SlugField("nomi", max_length=40, unique=True)
    position = models.PositiveIntegerField("o'rni", default=0)
    on = models.BooleanField("yoqilgan", default=True)
    created_at = models.DateTimeField("qo'shilgan", auto_now_add=True)
    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        verbose_name = "yo'riqnoma qoidasi"
        verbose_name_plural = "yo'riqnoma qoidalari"
        ordering = ["position", "pk"]

    def __str__(self) -> str:
        return self.name


class BotUser(Sealed):
    """Someone who wrote to the firm's Telegram bot in a private chat (telegram.py): their Telegram names, @username and
    language, and the name, role and access given on Bot users, in the sealed value. Their Telegram id, their place
    (waiting, member, hidden) and the times are plain. Only a member is answered by the bot's agent."""

    WAITING, MEMBER, HIDDEN = "waiting", "member", "hidden"

    telegram_id = models.BigIntegerField("Telegram ID", unique=True)
    status = models.CharField("holati", max_length=10, db_index=True, default=WAITING,
                              choices=[(WAITING, "kutmoqda"), (MEMBER, "ruxsati bor"), (HIDDEN, "yashirilgan")])
    messages = models.PositiveIntegerField("yozgan xabarlari", default=0)
    first_seen = models.DateTimeField("birinchi yozgan")
    last_seen = models.DateTimeField("oxirgi yozgan")
    hidden_at = models.DateTimeField("yashirilgan", null=True, blank=True)
    hidden_by = models.CharField("kim yashirgan", max_length=150, blank=True)
    granted_at = models.DateTimeField("ruxsat berilgan", null=True, blank=True)
    granted_by = models.CharField("kim ruxsat bergan", max_length=150, blank=True)
    answering = models.BigIntegerField("javob berilayotgan xabar", null=True, blank=True)   # agent.py: once, any worker

    class Meta:
        verbose_name = "bot foydalanuvchisi"
        verbose_name_plural = "bot foydalanuvchilari"
        ordering = ["-last_seen"]

    def __str__(self) -> str:
        return str(self.telegram_id)


class BotMessage(Sealed):
    """One message of a conversation with the bot (telegram.py, agent.py): what the person wrote, or what the agent
    answered. Its words (and an error's) are sealed; who, which way, when and — for an answer — the model, its tokens,
    its cost and how long it took are plain, to be counted and compared later."""

    IN, OUT = "in", "out"

    user = models.ForeignKey(BotUser, on_delete=models.CASCADE, related_name="conversation", verbose_name="kim bilan")
    direction = models.CharField("yo'nalish", max_length=3, choices=[(IN, "odam yozgan"), (OUT, "agent javobi")])
    at = models.DateTimeField("vaqti", db_index=True)
    kind = models.CharField("turi", max_length=20, default="text")
    telegram_message_id = models.BigIntegerField("Telegram xabar ID", null=True, blank=True)
    ok = models.BooleanField("yetkazildi", default=True)
    model = models.CharField("AI modeli", max_length=120, blank=True)
    prompt_tokens = models.PositiveIntegerField("so'rov tokenlari", null=True, blank=True)
    completion_tokens = models.PositiveIntegerField("javob tokenlari", null=True, blank=True)
    cost = models.DecimalField("narxi (USD)", max_digits=12, decimal_places=8, null=True, blank=True)
    seconds = models.FloatField("javob vaqti (s)", null=True, blank=True)

    class Meta:
        verbose_name = "bot xabari"
        verbose_name_plural = "bot xabarlari"
        ordering = ["pk"]
        indexes = [models.Index(fields=["user", "at"])]

    def __str__(self) -> str:
        return f"{self.user_id} {self.direction} {self.at:%Y-%m-%d %H:%M}"


class OpenRouter(Sealed):
    """Marketing → Connections → OpenRouter (openrouter.py): the API key, the model and the agent's instructions, and
    what OpenRouter said of the key, all in the sealed value. One row at most."""

    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        verbose_name = "OpenRouter"
        verbose_name_plural = "OpenRouter"

    def __str__(self) -> str:
        return "OpenRouter"


class Bitrix(Sealed):
    """Marketing → Connections → Bitrix24 (bitrix.py): the incoming webhook's URL, the funnel and the stage for a new
    deal, and what Bitrix24 said of them, all in the sealed value. One row at most."""

    updated_at = models.DateTimeField("o'zgartirilgan", auto_now=True)

    class Meta:
        verbose_name = "Bitrix24"
        verbose_name_plural = "Bitrix24"

    def __str__(self) -> str:
        return "Bitrix24"
