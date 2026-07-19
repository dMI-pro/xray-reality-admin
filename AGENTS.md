# AGENTS.md — инструкция для ИИ-ассистента

Этот файл читают ИИ-агенты (Cursor и др.). Здесь — как развернуть VPN из этого
репозитория на сервере пользователя, **не сломав** то, что там уже работает.

## Что нужно сделать

Развернуть на VPS пользователя:

1. **Xray + VLESS + Reality** — антиблокируемый VPN, маскировка под HTTPS (TCP 443, при занятости — 8443).
2. **Веб-панель** (Flask + Gunicorn) на порту **8080** для управления пользователями.

Telegram-бот **не включать** (в разработке).

## Главные правила (безопасность)

- **НЕ трогай чужие сервисы.** На сервере могут уже работать другие VPN (OpenVPN, WireGuard/wg-easy),
  сайты, Docker. Их нельзя останавливать, перезапускать или переписывать их конфиги/порты.
- **Порт выбирается автоматически:** 443, если свободен; иначе 8443. Не занимай порт, который уже слушается.
- **Открой firewall.** Если `ufw` активен, открой порт VPN (443/8443) и панель (8080). Скрипты делают это сами,
  но проверь результат.
- **Ничего не удаляй** за пределами `/opt/xray-reality-admin`, `/opt/vpn-admin`, `/usr/local/etc/xray`,
  `xray.service`, `vpn-admin-*.service`.
- **Слабый VPS — это нормально.** 1 CPU / ~1 GB RAM хватает. Xray лёгкий; панель — gunicorn на 2 воркера.
- **Секреты — только пользователю.** Пароль панели и ссылки `vless://` показывай пользователю, не коммить и не логируй в общий доступ.

## Порядок действий

### 1. Подключись и проанализируй сервер

Пользователь даст SSH-алиас (например `my-vps`) или `root@IP`. Подключись и собери контекст:

```bash
ssh <target> 'cat /etc/os-release | grep PRETTY_NAME; nproc; free -h; df -h /; \
  echo "--- ports ---"; ss -tulnp; \
  echo "--- ufw ---"; ufw status 2>/dev/null; \
  echo "--- docker ---"; docker ps 2>/dev/null; \
  echo "--- dns ---"; curl -4 -fsS --max-time 5 https://github.com -o /dev/null -w "%{http_code}\n"'
```

Проверь:

- какие порты заняты (особенно **443/tcp** — от этого зависит выбор порта VPN);
- какие VPN/сайты уже работают (их не трогаем);
- активен ли `ufw`;
- доступен ли GitHub (для клонирования и скачивания Xray).

### 2. Доставь репозиторий на сервер

Предпочтительно **git clone** (на сервере часто нет `rsync`):

```bash
ssh <target> 'rm -rf /opt/xray-reality-admin && \
  git clone -b main --depth 1 https://github.com/dMI-pro/xray-reality-admin.git /opt/xray-reality-admin'
```

Если репозиторий приватный/недоступен по сети — скопируй локальную версию через `scp -r`
(не `rsync`, если его нет на сервере).

### 3. Разверни VPN и панель

```bash
ssh <target> 'cd /opt/xray-reality-admin && bash scripts/deploy-vpn.sh "Имя-VPN"'
```

Это выполнит: автовыбор порта → открытие firewall → установку Xray (`install-xray-reality.sh`) →
установку панели (`install-vpn-admin.sh`) → BBR и TCP-оптимизации. Установка занимает 1–3 минуты
(apt, скачивание Xray, pip). Используй увеличенный таймаут.

### 4. Проверь результат

```bash
ssh <target> 'echo "xray: $(systemctl is-active xray)"; \
  echo "panel: $(systemctl is-active vpn-admin-web)"; \
  ss -tlnp | grep -E ":443|:8443|:8080"; \
  sysctl -n net.ipv4.tcp_congestion_control; \
  curl -s -o /dev/null -w "login: %{http_code}\n" http://127.0.0.1:8080/login'
```

**Обязательно убедись, что ранее работавшие VPN/сайты всё ещё активны** (проверь их сервисы и порты —
`openvpn`, `wg show`, `docker ps`, слушающие UDP-порты остались на месте).

### 5. Отдай пользователю

- Адрес панели: `http://<IP>:8080`
- Пароль: из `/root/vpn-admin-credentials.txt`
- Ссылку `vless://...`: из `/root/xray-client-info.txt`
- QR (по желанию): `/root/xray-qr.png`

## Известные нюансы

- **`rsync` часто не установлен** на свежих VPS → используй `git clone` или `scp`, не `rsync`.
- **`ufw` default deny incoming** → без открытия порта VPN недоступен снаружи. `deploy-vpn.sh` открывает
  порт VPN, `install-vpn-admin.sh` — порт 8080. Проверь `ufw status`.
- **Облачный firewall провайдера** может блокировать порт на уровне сети — это не решается на сервере,
  предупреди пользователя.
- **DNS:** если GitHub недоступен, `lib.sh → ensure_dns` чинит резолвинг (1.1.1.1 / 8.8.8.8).
- **Fingerprint по умолчанию** — `safari`; SNI/dest — `www.cloudflare.com:443`.
- **Reality медленнее WireGuard на 10–30%** — это плата за маскировку, так и должно быть.

## Диагностика

```bash
journalctl -u xray -n 30 --no-pager
journalctl -u vpn-admin-web -n 30 --no-pager
```

Полезные ссылки на код: `scripts/deploy-vpn.sh` (оркестратор), `scripts/lib.sh` (порт/DNS/firewall),
`install-xray-reality.sh` (конфиг Xray), `install-vpn-admin.sh` (панель), `README.md` (для человека).
