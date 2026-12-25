#!/bin/sh
# Mijoz panelida bot almashtirilsa (Marketing → Ulanishlar → Telegram bot), Marketolog o'sha botga O'ZI o'tadi: hech
# kim data/.env ni tahrirlab, restart qilmaydi. Har 30 soniyada paneldan hozirgi bot so'raladi (sync_bot.py); u
# data/.env dagidan boshqa bo'lsa — yangi token yoziladi va apply-env.sh ishga tushadi (yangi botni bulutdan chiqaradi,
# Hermes'ni restart qiladi, support ko'prigini qayta ulaydi: 1–2 daqiqa). Bir xil bo'lsa — hech narsa qilinmaydi.
#
#   sh sync-bot.sh             bir marta tekshirish (timer shuni chaqiradi)
#   sh sync-bot.sh --install   systemd timer'ni o'rnatish (root bilan): marketolog-bot-sync.timer
#
# Kanban'da ish ketayotgan bo'lsa apply-env.sh restart qilmaydi: belgi (data/.bot-sync-pending) qoladi va ish
# tugaguncha har tekshiruvda yana uriniladi. apply-env.sh boshqa sabab bilan tugamasa — ko'pi bilan 3 marta uriniladi
# (har urinish Hermes'ni restart qilishi mumkin: cheksiz takrorlanmasin); keyin bot yana almashguncha kutadi,
# o'zingiz esa: sh apply-env.sh.
# Token qiymati ekranga ham, jurnalga ham chiqmaydi (faqat botning ID'si).
# Jurnal: journalctl -u marketolog-bot-sync
set -e
cd "$(dirname "$0")"
DIR=$(pwd)

if [ "$1" = "--install" ]; then
    cat > /etc/systemd/system/marketolog-bot-sync.service <<EOF
[Unit]
Description=Marketolog: paneldagi Telegram botga ergashish (sync-bot.sh)

[Service]
Type=oneshot
WorkingDirectory=$DIR
ExecStart=/usr/bin/flock -n /run/marketolog-bot-sync.lock /bin/sh $DIR/sync-bot.sh
TimeoutStartSec=1800
EOF
    cat > /etc/systemd/system/marketolog-bot-sync.timer <<EOF
[Unit]
Description=Marketolog: paneldagi botni har 30 soniyada tekshirish

[Timer]
OnBootSec=90
OnUnitInactiveSec=30
AccuracySec=5

[Install]
WantedBy=timers.target
EOF
    systemctl daemon-reload
    systemctl enable --now marketolog-bot-sync.timer
    echo "o'rnatildi: marketolog-bot-sync.timer (har 30 soniyada)"
    exit 0
fi

[ -f data/.env ] || exit 0
HUID=$(sed -n 's/^HERMES_UID=\([0-9][0-9]*\).*/\1/p' .env 2>/dev/null | tail -1); export HUID="${HUID:-10000}"

status=0
python3 sync_bot.py || status=$?
[ "$status" = 0 ] || [ "$status" = 10 ] || exit "$status"
[ "$status" = 10 ] && echo 0 > data/.bot-sync-pending           # a new bot: the tries are counted anew
[ -f data/.bot-sync-pending ] || exit 0
tries=$(tr -cd '0-9' < data/.bot-sync-pending); tries=${tries:-0}
[ "$tries" -lt 3 ] || exit 0                                     # tried enough: left as it is until the bot changes again
rc=0
sh apply-env.sh || rc=$?
if [ "$rc" = 0 ]; then
    rm -f data/.bot-sync-pending
    echo "Marketolog yangi botda ishlayapti"
elif [ "$rc" != 3 ]; then                                        # 3: Kanban is busy, nothing was restarted — not a try
    echo $((tries + 1)) > data/.bot-sync-pending
    echo "apply-env.sh tugamadi ($((tries + 1))/3-urinish)"
fi
