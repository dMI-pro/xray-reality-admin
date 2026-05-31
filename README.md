# VPN на VPS: VLESS + Reality (Xray)

Антиблокируемый VPN с маскировкой под обычный HTTPS-трафик и Web-панелью для управления пользователями (аналог wg-easy для Xray).

**VLESS + Reality** чуть медленнее WireGuard (10–30%) — это плата за маскировку под HTTPS.

---

## Что внутри

| Компонент | Описание |
|-----------|----------|
| `install-xray-reality.sh` | Xray + VLESS + Reality на порту 443, BBR, systemd |
| `install-vpn-admin.sh` | Web-панель на Flask/Gunicorn (порт 8080) |
| `vpn-admin/` | Код панели: пользователи, ссылки, QR, статистика |
| `vpn-admin/bot.py` | Telegram-бот (опционально, по умолчанию выключен) |

---

## Быстрая установка

### 1. Скопируйте проект на VPS

```bash
scp install-xray-reality.sh root@YOUR_SERVER:/root/
scp -r vpn-admin install-vpn-admin.sh root@YOUR_SERVER:/root/
```

### 2. Установите VPN

```bash
ssh root@YOUR_SERVER
bash /root/install-xray-reality.sh "MyVPN-Name"
```

После установки на сервере:
- `/root/xray-client-info.txt` — ссылка и параметры
- `/root/xray-qr.png` — QR-код

### 3. Установите Web-панель

```bash
bash /root/install-vpn-admin.sh
```

Пароль и URL: `/root/vpn-admin-credentials.txt`

### 4. Настройте лимит трафика

```bash
cp /opt/vpn-admin/.env.example /opt/vpn-admin/.env   # если ещё нет
nano /opt/vpn-admin/.env
systemctl restart vpn-admin-web
```

```env
TRAFFIC_LIMIT_GB=3072      # лимит провайдера (Hostkey = 3072)
TRAFFIC_BILLING=outgoing     # исходящий трафик — как у большинства провайдеров
TRAFFIC_INTERFACE=           # пусто = авто (часто ens1, не eth0)
```

---

## Структура на VPS (ceh-vps)

На одном сервере два независимых проекта:

| Путь | Репозиторий | Ветка | Назначение |
|------|-------------|-------|------------|
| `/opt/xray-reality-admin/` | [GitHub](https://github.com/dMI-pro/xray-reality-admin) | **main** | Исходники VPN + скрипты обновления |
| `/opt/vpn-admin/` | — (runtime) | — | Рабочая панель, `.env`, `users.db` |
| `/opt/ceh-portal/` | gitflic (ceh-portal) | **staging** | Сайт в Docker |

```
GitHub main  ──git pull──►  /opt/xray-reality-admin/
                                    │
                          install-vpn-admin.sh
                                    ▼
                            /opt/vpn-admin/  ──►  systemctl restart vpn-admin-web
                                    │
                            sync config.json
                                    ▼
                              xray.service :443
```

**GitHub = одно место истины** для VPN. На VPS только pull + apply. Секреты и база пользователей остаются в `/opt/vpn-admin/`.

---

## Обновление после push в GitHub

### На компьютере (разработка)

```bash
git add .
git commit -m "feat: ..."
git push origin main
```

### На VPS (применить изменения VPN)

```bash
ssh ceh-vps
update-vpn
```

Или явно:

```bash
cd /opt/xray-reality-admin
git pull origin main
bash install-vpn-admin.sh
```

Перезапустить Xray тоже (если менялась логика sync конфига):

```bash
RESTART_XRAY=1 update-vpn
```

### Обновить маскировку Reality (SNI)

На уже установленном Xray (после `update-vpn`):

```bash
bash /opt/xray-reality-admin/scripts/set-reality-sni.sh www.microsoft.com
```

Пересобирает `config.json`, обновляет `server.json`, перезапускает Xray.  
**Коллегам нужно заново скопировать ссылку** из панели — в URL меняется `sni=`.

По умолчанию в новых установках: `www.microsoft.com` (Hostkey / NL).

---

```bash
update-portal              # ветка staging по умолчанию
update-portal staging
```

### Первичная настройка репозитория на VPS (один раз)

```bash
ssh ceh-vps
git clone https://github.com/dMI-pro/xray-reality-admin.git /opt/xray-reality-admin
bash /opt/xray-reality-admin/scripts/setup-vps-repo.sh
update-vpn
```

`setup-vps-repo.sh` создаёт команды `update-vpn` и `update-portal` в `/usr/local/bin/`.

---

Откройте `http://YOUR_SERVER_IP:8080`

| Функция | Описание |
|---------|----------|
| Dashboard | Статус Xray, RAM, Disk, трафик за месяц |
| Users | Список пользователей |
| Create user | Новый ключ для коллеги |
| Disable / Enable | Временно отключить ключ |
| Delete | Удалить пользователя |
| Link | VLESS-ссылка + **Copy link** |
| QR | Скачать QR для телефона |

Имя в приложении (v2rayNG / Happ Plus) = **имя пользователя** из панели, без префиксов.

При изменении пользователей Xray перезапускается автоматически.

---

## Статистика трафика

Панель считает **исходящий** трафик с сетевого интерфейса VPS — так же, как Hostkey и большинство провайдеров (`0 из 3072 GB`).

| Поле | Когда сбрасывается | Можно обнулить вручную? |
|------|-------------------|-------------------------|
| **Traffic (month)** | 1-го числа месяца; при первой установке панели | Да — см. ниже |
| **Since VPS reboot** | Только при **перезагрузке VPS** (`reboot`) | **Нет** — счётчики ядра Linux (`/proc/net/dev`) |

**Перезапуск Xray** (`systemctl restart xray`) или **панели** (`vpn-admin-web`) на «Since VPS reboot» **не влияет** — это не перезагрузка сервера.

- **Traffic (month)** — для квоты провайдера; считается с момента установки панели / с 1-го числа
- **Since VPS reboot** — справочно: весь трафик интерфейса с последней перезагрузки (сайт, Docker, VPN, всё остальное)
- Входящий трафик у Hostkey бесплатный и в квоту не входит

### Сбросить Traffic (month)

```bash
rm /opt/vpn-admin/data/traffic_counter.json
systemctl restart vpn-admin-web
```

После этого месячный счётчик снова **0 B** (базовая линия — текущие байты на интерфейсе).

### Сбросить Since VPS reboot

Только перезагрузка VPS:

```bash
reboot
```

После `reboot` счётчики интерфейса обнуляются ядром. Другого штатного способа нет.

> **Важно:** после перезагрузки VPS сервисы `xray` и `vpn-admin-web` поднимутся сами (включены через `systemctl enable`). Docker-контейнеры сайта обычно тоже стартуют автоматически — проверьте `docker ps`.

Если цифры месячного трафика не совпадают с панелью провайдера:
1. Проверьте `TRAFFIC_LIMIT_GB` — должен совпадать с тарифом
2. Провайдер может обновлять статистику с задержкой (часы/сутки)
3. Интерфейс в Linux может называться `ens1`, а в панели провайдера — `eth0` (это одно и то же)

---

## Если VPN или VPS упали

Скрипты установки включают автозапуск: `xray` и `vpn-admin-web` стартуют после перезагрузки VPS сами.

### VPN не подключается (Xray «упал»)

Подключитесь по SSH и выполните по порядку:

```bash
# 1. Статус
systemctl status xray --no-pager
systemctl is-active xray

# 2. Порт 443 слушается?
ss -tlnp | grep 443

# 3. Логи (последние ошибки)
journalctl -u xray -n 50 --no-pager

# 4. Перезапуск
systemctl restart xray
sleep 2
systemctl is-active xray
```

Если `failed` — проверьте конфиг:

```bash
/usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json
```

Частые причины:
- битый `config.json` после ручного редактирования — восстановите из панели (создайте/отключите пользователя → панель пересоберёт конфиг)
- порт 443 занят другим процессом: `ss -tlnp | grep 443`
- нет DNS: `printf "nameserver 1.1.1.1\n" > /etc/resolv.conf`

Панель и пользователи на месте — **ключи `vless://` не меняются**, переимпорт не нужен.

### Web-панель не открывается

```bash
systemctl status vpn-admin-web --no-pager
systemctl restart vpn-admin-web
ss -tlnp | grep 8080
journalctl -u vpn-admin-web -n 30 --no-pager
```

### VPS перезагрузился или упал (Hostkey, сбой питания)

После того как сервер снова доступен по SSH:

```bash
# VPN и панель (должны быть active)
systemctl is-active xray
systemctl is-active vpn-admin-web

# Если inactive — поднять
systemctl start xray vpn-admin-web

# Сайт в Docker
docker ps
# если контейнеры не Up:
cd /path/to/your/docker-compose   # ваш каталог проекта
docker compose up -d
```

Проверка снаружи:

```bash
curl -s -o /dev/null -w "site: %{http_code}\n" http://127.0.0.1:80
curl -s -o /dev/null -w "panel: %{http_code}\n" http://127.0.0.1:8080/login
nc -zv 127.0.0.1 443
```

**Since VPS reboot** на Dashboard после перезагрузки покажет **~0** — это нормально.

**Traffic (month)** после перезагрузки **не обнуляется** — продолжает считать дельту в рамках текущего месяца.

### VPS недоступен по SSH совсем

1. Проверьте статус сервера в панели Hostkey (Running / Stopped)
2. Запустите или перезагрузите VM из панели провайдера
3. Дождитесь ping/SSH, затем команды выше
4. Если не помогло — тикет в поддержку Hostkey (консоль VNC/KVM в панели)

### Быстрая шпаргалка

```bash
systemctl restart xray vpn-admin-web   # перезапуск VPN + панели
docker ps                              # сайт жив?
journalctl -u xray -f                  # логи VPN в реальном времени
reboot                                 # полная перезагрузка VPS (сброс Since VPS reboot)
```

---

## Подключение на телефоне

### Android — v2rayNG

1. [v2rayNG](https://play.google.com/store/apps/details?id=com.v2ray.ang)
2. «+» → **Import config from Clipboard** или QR
3. Settings → VPN MTU → `1280`, Private DNS → **Выкл.**

### iPhone — Happ Plus / Hiddify / Streisand

Вставьте ссылку `vless://...` или отсканируйте QR.

Проверка: [2ip.ru](https://2ip.ru) — должен показать IP VPS.

---

## VPN рядом с существующим сайтом

VPN (Xray) слушает **443/TCP** на хосте. Сайт в Docker обычно на **80** — порты не пересекаются.

Пример сосуществования:

| Сервис | Порт |
|--------|------|
| Frontend (Docker) | 80 |
| Backend | 1337 |
| Xray Reality | 443 |
| Web-панель | 8080 |

---

## Telegram-бот (опционально)

По умолчанию **не включается**. Для активации:

```bash
nano /opt/vpn-admin/.env
# TELEGRAM_BOT_TOKEN=...
# TELEGRAM_ADMIN_IDS=123456789
systemctl enable --now vpn-admin-bot
```

---

## Проверки

```bash
systemctl is-active xray
systemctl is-active vpn-admin-web
ss -tlnp | grep -E '443|8080'
sysctl net.ipv4.tcp_congestion_control   # bbr
```

---

## Структура проекта

```
xray-reality-admin/
├── install-xray-reality.sh
├── install-vpn-admin.sh
├── scripts/
│   ├── setup-vps-repo.sh    # один раз на VPS
│   ├── update-vpn.sh        # git pull + apply panel
│   └── update-portal.sh     # git pull + docker compose
├── vpn-admin/
│   ├── web.py
│   ├── bot.py                  # опционально
│   ├── .env.example
│   └── admin/ ...
├── .gitignore
├── PROMPT-new-vps.md
└── README.md
```

**Не коммитьте:** `.env`, ссылки `vless://`, пароли, QR-коды — они генерируются на сервере.

---

## Troubleshooting

**Панель не открывается**

```bash
systemctl status vpn-admin-web
ss -tlnp | grep 8080
ufw allow 8080/tcp   # если ufw active
```

**VPN не подключается / TLS handshake error**

Частая причина после смены SNI (`set-reality-sni.sh`):

1. На телефоне **удалите старый профиль** VPN полностью (не «обновить» — удалить и импорт заново)
2. В панели **Copy link** — в URL должно быть `sni=www.cloudflare.com` (или тот SNI, что на сервере)
3. Импортируйте новую ссылку в v2rayNG / Happ Plus
4. Android: Private DNS → **Выкл.**

Проверка на сервере:

```bash
systemctl status xray
/usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json
grep -A6 realitySettings /usr/local/etc/xray/config.json
```

Откат SNI на рабочий (cloudflare):

```bash
bash /opt/xray-reality-admin/scripts/set-reality-sni.sh www.cloudflare.com
```

На ceh-vps проверен dest: **cloudflare** стабильнее; microsoft тоже доступен, но после смены SNI клиенты обязаны переимпортировать ключ.

```bash
journalctl -u xray -n 30
systemctl restart xray
nc -zv YOUR_IP 443
```

**Трафик показывает старые цифры**

```bash
rm /opt/vpn-admin/data/traffic_counter.json
systemctl restart vpn-admin-web
```

**DNS на VPS**

```bash
printf "nameserver 1.1.1.1\n" > /etc/resolv.conf
```

---

## Удаление

```bash
systemctl stop xray vpn-admin-web vpn-admin-bot
systemctl disable xray vpn-admin-web vpn-admin-bot
rm -f /etc/systemd/system/xray.service /etc/systemd/system/vpn-admin-*.service
rm -rf /usr/local/bin/xray /usr/local/etc/xray /usr/local/share/xray /opt/vpn-admin
rm -f /etc/sysctl.d/99-vpn-performance.conf
systemctl daemon-reload
```
