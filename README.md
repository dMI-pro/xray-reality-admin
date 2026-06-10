# VPN на VPS: VLESS + Reality (Xray)

Антиблокируемый VPN с маскировкой под обычный HTTPS-трафик и Web-панелью для управления пользователями (аналог wg-easy для Xray).

**VLESS + Reality** чуть медленнее WireGuard (10–30%) — это плата за маскировку под HTTPS.

Работает на **Android, Windows, Mac, iPhone** — по Wi‑Fi и мобильному интернету.

---

## Что внутри

| Компонент | Описание |
|-----------|----------|
| `install-xray-reality.sh` | Xray + VLESS + Reality, BBR, IPv4-only, systemd |
| `install-vpn-admin.sh` | Web-панель на Flask/Gunicorn (порт 8080) |
| `scripts/deploy-vpn.sh` | Полный деплой одной командой (рекомендуется) |
| `scripts/setup-vps-repo.sh` | Клонирование репо + `update-vpn` на VPS |
| `scripts/update-vpn.sh` | `git pull` + обновление панели |
| `vpn-admin/` | Код панели: пользователи, ссылки, QR, статистика |
| `vpn-admin/bot.py` | Telegram-бот (опционально, по умолчанию выключен) |

---

## Быстрая установка на новом VPS

### Вариант A — репозиторий уже на сервере (рекомендуется)

```bash
ssh root@YOUR_SERVER
cd /opt/xray-reality-admin
BRANCH=new-trafic bash scripts/setup-vps-repo.sh   # один раз
bash scripts/deploy-vpn.sh "MyVPN-Name"
```

### Вариант B — с нуля через git clone

```bash
ssh root@YOUR_SERVER
git clone -b new-trafic https://github.com/dMI-pro/xray-reality-admin.git /opt/xray-reality-admin
BRANCH=new-trafic bash /opt/xray-reality-admin/scripts/setup-vps-repo.sh
bash /opt/xray-reality-admin/scripts/deploy-vpn.sh "MyVPN-Name"
```

### Вариант C — вручную (как раньше)

```bash
scp install-xray-reality.sh install-vpn-admin.sh -r vpn-admin root@YOUR_SERVER:/root/
ssh root@YOUR_SERVER
bash /root/install-xray-reality.sh "MyVPN-Name"
bash /root/install-vpn-admin.sh
```

После установки:
- `/root/xray-client-info.txt` — ссылка и параметры
- `/root/xray-qr.png` — QR-код
- `/root/vpn-admin-credentials.txt` — URL и пароль панели

---

## VPN рядом с Docker-сайтом (80 + 443 заняты)

Если на VPS уже крутится сайт в Docker на **80** и **443** — VPN **не трогает** эти порты.

Скрипт `pick_reality_port()` автоматически выбирает порт:

| Ситуация | Порт VPN |
|----------|----------|
| 443 свободен | **443** |
| 443 занят (Docker) | **8443** |

Пример **warehouse-vps** (antiquar в Docker):

| Сервис | Порт |
|--------|------|
| Docker proxy (сайт) | 80, 443 |
| MinIO | 9000, 9001 |
| **Xray Reality** | **8443** |
| Web-панель | 8080 |

В `.env` панели обязательно:

```env
REALITY_PORT=8443
```

Панель подставит порт в `vless://` ссылки автоматически. **SNI/dest** остаются `www.cloudflare.com:443` — это нормально.

---

## IPv4-only (важно для Mac и всех клиентов)

На многих VPS **нет IPv6-интернета**. Mac и iOS по умолчанию предпочитают IPv6 → «подключено, но интернета нет».

Скрипты установки и панель автоматически настраивают:
- `domainStrategy: UseIPv4`
- блокировку IPv6-назначений (`::/0`)
- `freedom` outbound только через IPv4

После `update-vpn` эти настройки сохраняются.

---

## Структура на VPS

На одном сервере могут жить несколько проектов:

| Путь | Репозиторий | Ветка | Назначение |
|------|-------------|-------|------------|
| `/opt/xray-reality-admin/` | [GitHub](https://github.com/dMI-pro/xray-reality-admin) | **new-trafic** | Исходники VPN + скрипты |
| `/opt/vpn-admin/` | — (runtime) | — | Панель, `.env`, `users.db` |
| `/var/www/...` | свой репо | — | Сайт в Docker |

```
GitHub new-trafic  ──git pull──►  /opt/xray-reality-admin/
                                        │
                              install-vpn-admin.sh
                                        ▼
                                /opt/vpn-admin/  ──►  vpn-admin-web :8080
                                        │
                                sync config.json
                                        ▼
                                  xray.service :443 или :8443
```

**GitHub = источник истины** для кода VPN. На VPS только `pull` + apply. Секреты и база — в `/opt/vpn-admin/`.

---

## Обновление после push в GitHub

### На компьютере (разработка)

```bash
git add .
git commit -m "feat: ..."
git push origin new-trafic
```

### На VPS

```bash
ssh YOUR_SERVER
update-vpn                    # текущая ветка на VPS
update-vpn new-trafic         # явно
RESTART_XRAY=1 update-vpn     # с перезапуском Xray
```

---

## Web-панель

`http://YOUR_SERVER_IP:8080`

| Функция | Описание |
|---------|----------|
| Dashboard | Статус Xray, RAM, Disk, трафик за месяц, трафик по пользователям |
| Users | Список пользователей |
| Create user | Новый ключ для коллеги |
| Disable / Enable | Временно отключить ключ |
| Delete | Удалить пользователя |
| Link | VLESS-ссылка + **Copy link** |
| QR | Скачать QR для телефона |

Имя в приложении = **имя пользователя** из панели (например `ivan`), без префиксов.

При изменении пользователей Xray перезапускается автоматически.

### Настройка `.env`

```bash
nano /opt/vpn-admin/.env
systemctl restart vpn-admin-web
```

```env
TRAFFIC_LIMIT_GB=3072       # лимит провайдера (Hostkey = 3072)
TRAFFIC_BILLING=outgoing    # исходящий трафик
TRAFFIC_INTERFACE=          # пусто = авто
REALITY_PORT=8443           # порт в vless-ссылке (443 или 8443)
REALITY_FINGERPRINT=chrome  # см. таблицу клиентов ниже
XRAY_API_PORT=10085
```

---

## Подключение на всех устройствах

Одна ссылка `vless://...` из панели (**Copy link**). Работает по Wi‑Fi и мобильному интернету.

### Fingerprint (`REALITY_FINGERPRINT`)

| Платформа | Приложение | Fingerprint |
|-----------|------------|-------------|
| Android | [v2rayNG](https://play.google.com/store/apps/details?id=com.v2ray.ang) | `chrome` |
| Windows | [v2rayN](https://github.com/2dust/v2rayN), Nekoray | `chrome` |
| Mac | V2Box, Streisand, FoXray | `chrome` или `safari` |
| iPhone | Happ Plus, Hiddify, Streisand | `chrome` или `safari` |

По умолчанию в `.env`: **`chrome`** (Android + Windows).  
Если на Mac/iPhone нет интернета — смените на `safari`, перезапустите панель, скопируйте ссылку заново.

### Android — v2rayNG

1. «+» → **Import config from Clipboard** или QR
2. **Routing** → Global (проксировать всё)
3. Settings → VPN MTU → `1280`
4. Settings → **Private DNS → Выкл.** (обязательно!)

### Windows — v2rayN

1. Servers → Import from clipboard
2. Режим: **Global** (глобальный прокси)
3. Системный прокси: включить при подключении

### Mac — V2Box / Streisand

1. Импорт ссылки `vless://...`
2. Режим: **Global / Proxy all**
3. DNS: **Remote** → `8.8.8.8` или `1.1.1.1`
4. IPv6: **выключить** (если есть опция)

### iPhone — Happ Plus / Hiddify

1. Вставить ссылку или QR
2. Режим: глобальный VPN
3. При проблемах: переимпорт с `fp=safari`

### Проверка

[2ip.ru](https://2ip.ru) — должен показать **IP VPS**, не ваш домашний/мобильный.

---

## Статистика трафика

Панель считает **исходящий** трафик с сетевого интерфейса VPS.

| Поле | Когда сбрасывается |
|------|-------------------|
| **Traffic (month)** | 1-го числа месяца; при первой установке |
| **Since VPS reboot** | Только при `reboot` |
| **Per-user traffic** | Накопительно (Xray Stats API) |

Сбросить месячный счётчик:

```bash
rm /opt/vpn-admin/data/traffic_counter.json
systemctl restart vpn-admin-web
```

---

## Если VPN или VPS упали

Скрипты включают автозапуск: `xray` и `vpn-admin-web` стартуют после перезагрузки.

### VPN не подключается

```bash
systemctl status xray --no-pager
ss -tlnp | grep -E '443|8443'
journalctl -u xray -n 50 --no-pager
systemctl restart xray
/usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json
```

Частые причины:
- неверный порт в ссылке (443 vs 8443) — проверьте `REALITY_PORT` в `.env`
- старый профиль после смены SNI — удалите и импортируйте заново
- Android Private DNS включён — выключить
- Mac без интернета — IPv4-only уже в конфиге; попробуйте `fp=safari`

### Подключено, но интернета нет

1. **Android:** Private DNS → Выкл.
2. **Mac/iPhone:** DNS → Remote `8.8.8.8`, IPv6 → Выкл.
3. **Все:** режим Global, не Split/Rule.
4. На сервере проверьте IPv4:

```bash
curl -4 -fsS https://ifconfig.me    # OK
curl -6 -fsS https://ifconfig.me    # часто FAIL — нормально
grep domainStrategy /usr/local/etc/xray/config.json
```

### Web-панель не открывается

```bash
systemctl restart vpn-admin-web
ss -tlnp | grep 8080
ufw allow 8080/tcp   # если ufw active
```

### Docker-сайт после установки VPN

VPN не занимает 80/443 если они уже в Docker. Проверка:

```bash
docker ps
curl -sk -o /dev/null -w "%{http_code}\n" https://127.0.0.1:443
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:80
```

---

## Telegram-бот (опционально)

По умолчанию **не включается**:

```bash
nano /opt/vpn-admin/.env
# TELEGRAM_BOT_TOKEN=...
# TELEGRAM_ADMIN_IDS=123456789
systemctl enable --now vpn-admin-bot
```

---

## Проверки после установки

```bash
systemctl is-active xray
systemctl is-active vpn-admin-web
ss -tlnp | grep -E '8443|443|8080'
sysctl net.ipv4.tcp_congestion_control   # bbr
curl -s -o /dev/null -w "panel: %{http_code}\n" http://127.0.0.1:8080/login
```

---

## Структура проекта

```
xray-reality-admin/
├── install-xray-reality.sh
├── install-vpn-admin.sh
├── scripts/
│   ├── lib.sh               # общие функции (порт, DNS, .env)
│   ├── deploy-vpn.sh        # полный деплой
│   ├── setup-vps-repo.sh    # один раз на VPS
│   ├── update-vpn.sh        # git pull + apply
│   ├── update-portal.sh     # docker compose (ceh-portal)
│   └── set-reality-sni.sh   # смена маскировки SNI
├── vpn-admin/
│   ├── web.py
│   ├── bot.py
│   ├── .env.example
│   └── admin/ ...
├── PROMPT-new-vps.md
└── README.md
```

**Не коммитьте:** `.env`, ссылки `vless://`, пароли, QR — генерируются на сервере.

---

## Известные VPS

| SSH alias | IP | VPN порт | Сайт |
|-----------|-----|----------|------|
| `ceh-vps` | 151.243.176.232 | 443 | Docker 80, 1337 |
| `warehouse-vps` | 82.24.123.207 | **8443** | Docker 80, 443, 9000 |

---

## Удаление VPN (сайт не трогается)

```bash
systemctl stop xray vpn-admin-web vpn-admin-bot
systemctl disable xray vpn-admin-web vpn-admin-bot
rm -f /etc/systemd/system/xray.service /etc/systemd/system/vpn-admin-*.service
rm -rf /usr/local/bin/xray /usr/local/etc/xray /usr/local/share/xray /opt/vpn-admin
rm -f /etc/sysctl.d/99-vpn-performance.conf
systemctl daemon-reload
```

Docker-контейнеры сайта продолжат работать на 80/443.
