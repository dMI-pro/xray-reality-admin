# VPN на VPS за пару команд

Готовый набор скриптов для развёртывания **Xray + VLESS + Reality** и **Web-панели** управления пользователями.

- Маскировка под обычный HTTPS-трафик
- Одна ссылка на телефон, компьютер и планшет
- Создание ключей для друзей и коллег через браузер
- Работает рядом с сайтом в Docker — порты не ломаются

**Требования:** VPS на Ubuntu/Debian, доступ по SSH под `root`.

---

## Установка за 3 шага

### 1. Подключитесь к серверу

```bash
ssh root@ВАШ_IP
```

### 2. Скачайте репозиторий

```bash
git clone -b main https://github.com/dMI-pro/xray-reality-admin.git /opt/xray-reality-admin
cd /opt/xray-reality-admin
bash scripts/setup-vps-repo.sh
```

`setup-vps-repo.sh` выполняется **один раз** — создаёт команду `update-vpn` для будущих обновлений.

### 3. Запустите установку

```bash
bash scripts/deploy-vpn.sh "Мой-VPN"
```

Скрипт сам:

- установит Xray и VPN
- поднимет Web-панель на порту **8080**
- сохранит пароль и ссылки в `/root/`

**Готово.** Откройте в браузере:

```
http://ВАШ_IP:8080
```

Пароль — в файле `/root/vpn-admin-credentials.txt`

---

## Какой порт выберет VPN

Скрипт проверяет порт **443** на сервере:


| На сервере                          | Порт VPN | Что это значит                            |
| ----------------------------------- | -------- | ----------------------------------------- |
| 443 **свободен**                    | **443**  | VPN на стандартном HTTPS-порту            |
| 443 **занят** (сайт, Docker, nginx) | **8443** | VPN на отдельном порту, сайт не трогается |


Ничего вручную указывать не нужно — всё автоматически.

Панель сама подставит правильный порт в ссылки `vless://`.  
В ссылке может быть `:8443`, а маскировка (SNI) — `www.cloudflare.com:443`. Так и должно быть.

Проверить, какой порт занят:

```bash
ss -tlnp | grep -E ':443|:8443'
```

Принудительно задать порт (если нужно):

```bash
REALITY_PORT=8443 bash scripts/deploy-vpn.sh "Мой-VPN"
```

---

## Подключение с телефона и компьютера

1. Войдите в панель → **Users** → создайте пользователя
2. Нажмите **Copy link** или отсканируйте QR
3. Вставьте ссылку в приложение:


| Устройство | Приложение                                                             |
| ---------- | ---------------------------------------------------------------------- |
| Android    | [v2rayNG](https://play.google.com/store/apps/details?id=com.v2ray.ang) |
| iPhone     | Happ Plus, Hiddify                                                     |
| Mac        | Happ, V2Box                                                            |
| Windows    | [v2rayN](https://github.com/2dust/v2rayN)                              |


**Важно:**

- Режим подключения: **Global** (весь трафик через VPN)
- На Android: **Private DNS → Выкл.**
- После смены ключа — удалите старый профиль, импортируйте новый

Проверка: откройте [2ip.ru](https://2ip.ru) — должен показаться IP вашего VPS.

---

## Web-панель


| Раздел           | Что делает                       |
| ---------------- | -------------------------------- |
| Dashboard        | Статус VPN, память, диск, трафик |
| Users            | Список пользователей             |
| Create user      | Новый ключ                       |
| Disable / Enable | Временно выключить ключ          |
| Delete           | Удалить пользователя             |
| Copy link / QR   | Ссылка и QR для клиента          |


Имя в VPN-приложении = имя пользователя из панели (например `ivan`).

---

## VPN рядом с сайтом в Docker

Если на VPS уже работает сайт на **80** и **443** — VPN **не займёт** эти порты.

Типичная схема:

```
Сайт (Docker)     →  80, 443
VPN (Xray)        →  443  или  8443  (автоматически)
Панель            →  8080
```

Сайт продолжит работать как раньше.

---

## Обновление

После изменений в репозитории на сервере:

```bash
ssh root@ВАШ_IP
update-vpn
```

Или явно:

```bash
update-vpn main
```

---

## Настройки панели (по желанию)

Файл `/opt/vpn-admin/.env`:

```bash
nano /opt/vpn-admin/.env
systemctl restart vpn-admin-web
```

```env
# Лимит исходящего трафика VPS в GB (укажите по тарифу провайдера)
TRAFFIC_LIMIT_GB=3072

# Порт в ссылке vless:// (заполняется автоматически при установке)
REALITY_PORT=443

# Пароль панели, порт веб-интерфейса и др. — см. vpn-admin/.env.example
```

---

## Если что-то не работает

### VPN не подключается

```bash
systemctl status xray
systemctl restart xray
journalctl -u xray -n 30 --no-pager
```

### Подключился, но интернета нет

1. Удалите старый профиль в приложении, импортируйте ссылку заново
2. Android: Private DNS → **Выкл.**
3. Режим: **Global**, не Split

### Панель не открывается

```bash
systemctl restart vpn-admin-web
ss -tlnp | grep 8080
```

Если включён firewall:

```bash
ufw allow 8080/tcp
ufw allow 8443/tcp   # или 443/tcp — смотря какой порт у VPN
```

### Быстрая проверка после установки

```bash
systemctl is-active xray
systemctl is-active vpn-admin-web
ss -tlnp | grep -E '443|8443|8080'
```

---

## Что внутри репозитория

```
xray-reality-admin/
├── scripts/
│   ├── deploy-vpn.sh        ← полная установка (начните с этого)
│   ├── setup-vps-repo.sh    ← один раз, настройка git и update-vpn
│   ├── update-vpn.sh        ← обновление панели
│   └── lib.sh               ← общие функции для скриптов (не запускать отдельно)
├── install-xray-reality.sh
├── install-vpn-admin.sh
└── vpn-admin/               ← код Web-панели
```

`lib.sh` — вспомогательный файл: автовыбор порта 443/8443, проверка DNS, настройка `.env`. Его вызывают другие скрипты, вручную запускать не нужно.

---

## Telegram-бот

> **Пока недоступен** — управление через Telegram в разработке и не работает.

Сейчас используйте только **Web-панель** (`http://ВАШ_IP:8080`): пользователи, ссылки, QR, вкл/выкл ключей.

Код бота (`vpn-admin/bot.py`) есть в репозитории, но при установке сервис **не включается**.

---

## Удаление VPN

Сайт и Docker при этом не затрагиваются:

```bash
systemctl stop xray vpn-admin-web vpn-admin-bot
systemctl disable xray vpn-admin-web vpn-admin-bot
rm -f /etc/systemd/system/xray.service /etc/systemd/system/vpn-admin-*.service
rm -rf /usr/local/bin/xray /usr/local/etc/xray /usr/local/share/xray /opt/vpn-admin
systemctl daemon-reload
```

---

## Лицензия и безопасность

- Не публикуйте пароли, ссылки `vless://` и файл `.env` — они создаются на вашем сервере
- Каждому человеку — отдельный ключ через панель
- Репозиторий — только код; ваши ключи и база пользователей хранятся на VPS в `/opt/vpn-admin/`

