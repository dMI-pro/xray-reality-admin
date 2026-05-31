# Промпт: развернуть VPN + Web-панель на новом VPS

Скопируй текст ниже в новый чат (или отправь ассистенту).  
**Telegram-бот НЕ нужен** — только VPN и Web UI.

---

## Задача

Разверни на VPS **антиблокируемый VPN** и **Web-панель администрирования** (как wg-easy, но для Xray Reality).

SSH-алиас: **`ceh-vps`** (должен работать по ключу, без пароля).  
Если не подключается — попроси креды у пользователя.

Локальный проект с готовыми скриптами: **`/Users/dmi/Documents/Project/vpn-create`**

---

## Что нужно установить

### 1. Xray + VLESS + Reality (основной VPN)

- Протокол: **VLESS + Reality + XTLS Vision**
- Порт: **443/TCP** (маскировка под HTTPS)
- SNI/dest: **`www.microsoft.com:443`** (или `www.cloudflare.com:443`)
- Fingerprint: **chrome**
- Flow: **xtls-rprx-vision**
- Автозапуск через **systemd** (`xray.service`)

**Оптимизации сервера (sysctl):**
- BBR (`net.ipv4.tcp_congestion_control = bbr`)
- Увеличенные TCP-буферы
- TCP Fast Open, MTU probing
- `net.ipv4.ip_forward` не нужен (это proxy, не WireGuard)

**Скрипт:** `install-xray-reality.sh`

```bash
scp install-xray-reality.sh root@ceh-vps:/root/
ssh ceh-vps
bash /root/install-xray-reality.sh "CEH-VPS-Reality"
```

После установки сохранить:
- ссылку `vless://...`
- QR-код `/root/xray-qr.png`
- параметры `/root/xray-client-info.txt`

---

### 2. Web-панель администрирования (БЕЗ Telegram-бота)

Лёгкая панель на **Flask + Gunicorn**, порт **8080**.

**Функции панели:**

| Функция | Описание |
|---------|----------|
| Login | Пароль из `/opt/vpn-admin/.env` |
| Dashboard | Статус Xray, RAM, Disk, исходящий трафик за месяц |
| Users | Список всех пользователей |
| Create user | Создать ключ для коллеги |
| Disable / Enable | Временно отключить/включить ключ |
| Delete | Удалить пользователя |
| Link | Показать VLESS-ссылку + кнопка **Copy link** |
| QR | Скачать QR-код для телефона |

**При любом изменении пользователей** — автоматически обновляется `/usr/local/etc/xray/config.json` и перезапускается Xray.

**Имя в приложении (v2rayNG / Happ Plus):** только имя пользователя из панели (например `ivan`), **без** префикса `VPN-Reality-`.

**Формат ссылки:**
```
vless://UUID@IP:443?encryption=none&flow=xtls-rprx-vision&security=reality&sni=www.microsoft.com&fp=chrome&pbk=...&sid=...&type=tcp&headerType=none#ivan
```

**Dashboard — статистика:**
- **RAM / Disk** — как `free` и `df`
- **Traffic (month, исходящий)** — исходящий трафик с момента установки панели / с 1-го числа месяца
- **Traffic quota** — `X GB из Y GB` + прогресс-бар
- **Since reboot** — справочно: весь трафик интерфейса с перезагрузки (сайт + VPN + всё остальное)

Лимит и режим учёта в `/opt/vpn-admin/.env`:
```env
TRAFFIC_LIMIT_GB=3072
TRAFFIC_BILLING=outgoing
TRAFFIC_INTERFACE=
```
(автоопределение лимита с VPS невозможно — провайдер не отдаёт его на сервере! У Hostkey = 3072 GB исходящего)

**Telegram-бот:** НЕ устанавливать, НЕ настраивать.  
В `.env` оставить пустым:
```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_ADMIN_IDS=
```
Сервис `vpn-admin-bot` не включать.

**Скрипт:** `install-vpn-admin.sh`

```bash
scp -r vpn-admin install-vpn-admin.sh root@ceh-vps:/root/
ssh ceh-vps
bash /root/install-vpn-admin.sh
```

После установки:
- Web UI: `http://IP:8080`
- Пароль: `/root/vpn-admin-credentials.txt`

---

## Структура проекта

```
vpn-create/
├── install-xray-reality.sh    # VPN (Xray + Reality + BBR)
├── install-vpn-admin.sh       # Web-панель (без бота)
├── vpn-admin/
│   ├── web.py                 # Flask app
│   ├── admin/
│   │   ├── config.py          # .env, TRAFFIC_LIMIT_GB
│   │   ├── users.py           # SQLite база пользователей
│   │   ├── xray.py            # sync Xray config, build vless links
│   │   ├── service.py         # create/disable/enable/delete users
│   │   └── stats.py           # RAM, Disk, traffic counter
│   ├── templates/             # dashboard, users, link, login
│   └── requirements.txt       # flask, gunicorn, qrcode (без telegram)
└── README.md
```

---

## Клиенты на телефоне

**Android:** v2rayNG — Import from Clipboard или QR  
**iPhone:** Happ Plus / Hiddify / Streisand — вставить ссылку `vless://...`

Проверка: https://2ip.ru — должен показать IP VPS.

---

## Порядок установки на новом VPS

1. Подключиться: `ssh ceh-vps`
2. Установить VPN: `bash install-xray-reality.sh "Имя"`
3. Скопировать и установить панель: `bash install-vpn-admin.sh`
4. Открыть `http://IP:8080`, войти по паролю
5. Создать пользователей для коллег через **Users → Create user**
6. Выдать ссылку (**Copy link**) или QR

---

## Проверки после установки

```bash
systemctl is-active xray
systemctl is-active vpn-admin-web
ss -tlnp | grep -E '443|8080'
sysctl net.ipv4.tcp_congestion_control   # bbr
curl -s http://127.0.0.1:8080/login -o /dev/null -w "%{http_code}\n"
```

---

## Важные ограничения

- **WireGuard не использовать** — только Xray Reality
- **Telegram-бот не делать**
- Reality медленнее WireGuard на 10–30% — это нормально (плата за маскировку)
- Один ключ можно на нескольких устройствах одного человека; для коллег — отдельный ключ каждому
- При смене имени в ссылке — коллеге нужно переимпортировать конфиг в приложение

---

## Известный VPS (ceh-vps)

| | |
|---|---|
| SSH | `ssh ceh-vps` |
| IP | `151.243.176.232` |
| OS | Ubuntu 24.04 |
| SSH по ключу | работает |
| Провайдер | Hostkey, лимит 3072 GB исходящего |
| Сайт | Docker на портах 80, 1337, 9005, 9006 |
| VPN | 443, Web UI 8080 |

---

## Если что-то не работает

- DNS на VPS: `printf "nameserver 1.1.1.1\n" > /etc/resolv.conf`
- Xray: `journalctl -u xray -n 30`
- Панель: `journalctl -u vpn-admin-web -n 30`
- Порт 8080 закрыт: `ufw allow 8080/tcp` (если ufw active)
- Android: отключить Private DNS
