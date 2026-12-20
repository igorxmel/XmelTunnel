"""Tiny translation layer: English text is the key, Russian is looked up in RU.

tr("Tunnel is up") -> "Туннель поднят" when the language is Russian.
Placeholders use str.format: tr("Exit: {ip}", ip=...).
"""

from __future__ import annotations

LANGS = {"en": "English", "ru": "Русский"}
_lang = "en"


def system_language() -> str:
    try:
        import ctypes

        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return "ru" if primary == 0x19 else "en"
    except Exception:  # noqa: BLE001 — not Windows or no access: English
        return "en"


def set_language(code: str | None) -> None:
    global _lang
    _lang = code if code in LANGS else system_language()


def language() -> str:
    return _lang


def tr(text: str, **kw) -> str:
    out = RU.get(text, text) if _lang == "ru" else text
    return out.format(**kw) if kw else out


REMOVE_EN = ("XmelTunnel will undo everything it changed on this PC:\n"
             "• the PAC address in Windows proxy settings (your previous one comes back)\n"
             "• the Claude Code proxy in ~/.claude/settings.json\n"
             "• autostart\n"
             "• its own settings and log\n\n"
             "Your server is not touched. After that just delete XmelTunnel.exe.\n\nContinue?")

RU = {
    "View list contents…": "Содержимое списков…",
    "General": "Основные",
    "Messaging": "Общение",
    "Video and music": "Видео и музыка",
    "Games": "Игры",
    "Privacy": "Приватность",
    "AI services": "Сервисы ИИ",
    "Development": "Разработка",
    "VPN server": "Сервер VPN",
    "Use the main VPN selection": "Как на главной странице",
    "Main VPN server unavailable": "Основной сервер VPN недоступен",
    "Traffic assigned to the main VPN is blocked. Choose a server.":
        "Трафик основного VPN заблокирован. Выберите сервер.",
    "Server missing": "Сервер недоступен",
    "profile off": "профиль выключен",
    "Select a VPN server from the list.": "Выберите сервер VPN из списка.",
    "Could not resolve your server address.": "Не удалось определить IP-адрес вашего сервера.",
    "Type to search. Select a server from the list to use it only for this profile.":
        "Введите название для поиска. Выбор сервера действует только для этого профиля.",
    "This server is unavailable. TUN will block this profile until you choose another server.":
        "Сервер недоступен. При включённом TUN трафик профиля заблокирован. Выберите другой сервер.",
    "To pick a separate server, use the built-in VPN client.":
        "Чтобы выбрать отдельный сервер, переключитесь на встроенный VPN-клиент.",
    "Only this profile uses this choice. Blocking, direct and personal server rules take priority.":
        "Выбор действует только для этого профиля. У блокировки, прямых правил и вашего сервера приоритет выше.",
    "Matching programs appear when they connect to these sites.":
        "Подключившиеся программы появятся в профиле на главной странице.",
    "No matching connections": "Сейчас нет подключений по этим правилам",
    "Connect the VPN to see active programs.": "Включите VPN, чтобы увидеть активные программы.",
    "Check backups": "Проверить резерв",
    "Checks this selection without saving or switching.":
        "Проверка выбранных серверов без сохранения и переключения.",
    "Measuring HTTPS response times…": "Измеряем время ответа по HTTPS…",
    "The selected network adapter is unavailable.": "Выбранный сетевой адаптер недоступен.",
    "Connect the VPN once to install sing-box.": "Для установки sing-box один раз подключите VPN.",
    "Could not start the test. Check the server settings.":
        "Проверка не запустилась. Проверьте настройки серверов.",
    "Timed out": "Тайм-аут",
    "Check failed": "Ошибка проверки",
    "Backups responding · {n} of {total}. Route unchanged.":
        "Ответили резервные серверы · {n} из {total}. Маршрут не менялся.",
    "Personal tunnel stopped": "Личный туннель остановился",
    "The local SSH or proxy process exited unexpectedly. Check the server settings and the application log.":
        "Процесс SSH или локального прокси неожиданно завершился. Проверьте настройки сервера и журнал программы.",
    "Network events": "События сети",
    "All events": "Все события",
    "Switches": "Переключения",
    "Issues": "Сбои",
    "Network and recovery": "Сеть и восстановление",
    "Network": "Сеть",
    "Time": "Время",
    "Event": "Событие",
    "Server change": "Серверы",
    "Removed server": "Удалённый сервер",
    "Clear history": "Очистить историю",
    "Clear all network events? This leaves the application log intact.":
        "Удалить все события сети? Обычный журнал программы сохранится.",
    "No events in this category": "В этой категории пока нет событий",
    "No network events yet": "Событий сети пока нет",
    "Switches, failures and recovery events will appear here.":
        "Здесь появятся переключения серверов, сбои и события восстановления.",
    "Showing {n} of {total}": "Показано {n} из {total}",
    "Last {n} events on this device": "Последние {n} событий на этом устройстве",
    "Cannot save history. Changes are in memory only.":
        "Не удалось записать историю. Изменения хранятся только в памяти.",
    "VPN selection changed": "Изменён выбор VPN",
    "You changed the primary VPN selection. This records your choice, even if the VPN was off.":
        "Вы изменили основной сервер или режим автовыбора. Здесь фиксируется ваш выбор, даже если VPN был выключен.",
    "Switch history and diagnostics": "История переключений и диагностика",
    "Switched after failures": "Переход после сбоя",
    "Three HTTPS checks failed in a row. The next responding server now handles new connections. Existing connections keep their original path.":
        "Три проверки HTTPS подряд завершились ошибкой. Новые соединения направлены через первый ответивший сервер. Открытые соединения сохранили прежний маршрут.",
    "Preferred server restored": "Возврат после проверки",
    "The preferred available server passed two checks after a switch. At least a minute has elapsed since that switch.":
        "Приоритетный из доступных серверов успешно прошёл две проверки. С предыдущего переключения прошла как минимум минута.",
    "Active server detected": "Обнаружен активный сервер",
    "The routing engine reported this selection. The reason for the earlier change is unknown.":
        "При сверке с работающим VPN обнаружен этот маршрут. Причина предыдущего переключения неизвестна.",
    "Primary missing": "Основной сервер отсутствует",
    "The primary is missing from the current list. Check the subscription and review the backup rule.":
        "Основного сервера нет в текущем списке. Проверьте подписку и правило резерва.",
    "No servers responded": "Нет доступных серверов",
    "None of the configured options passed the check. Compare the direct path and test the backups. The test site itself may be unavailable.":
        "Ни один доступный вариант не прошёл проверку. Сравните с прямым маршрутом и проверьте резерв. Возможна недоступность самого проверочного сайта.",
    "Server responding again": "Сервер снова отвечает",
    "The current server passed an HTTPS check after the whole group failed.":
        "После сбоя всей группы текущий сервер успешно прошёл проверку HTTPS.",
    "Three failed HTTPS checks": "Три ошибки HTTPS подряд",
    "The test address did not respond successfully three times. Compare routes under Status and paths before changing servers.":
        "Три проверки контрольного адреса подряд завершились ошибкой. Прежде чем менять сервер, сравните маршруты в разделе «Состояние и пути».",
    "HTTPS responding again": "HTTPS снова работает",
    "A successful response arrived on the same path after three or more failures.":
        "После трёх или более ошибок на том же маршруте получен успешный ответ.",
    "No network adapter": "Нет сетевого подключения",
    "Windows has no usable network address or default route. Check Wi-Fi or the network cable.":
        "Windows не нашла подходящий сетевой адрес или маршрут по умолчанию. Проверьте Wi-Fi или сетевой кабель.",
    "Network changed": "Сеть изменилась",
    "The network address or gateway changed. The client waits for a stable connection before checking routes.":
        "Изменился сетевой адрес или шлюз. Программа ждёт стабильного подключения перед проверкой маршрутов.",
    "Resume or long pause": "Выход из сна или пауза",
    "Windows reported a resume or monitoring paused for more than 18 seconds. Old measurements were discarded.":
        "Windows сообщила о выходе из сна или перерыв между замерами превысил 18 секунд. Прежние замеры сброшены.",
    "Rechecking routes": "Повторная проверка",
    "The network has settled. The client is checking the active routes and adapter bindings.":
        "Сетевые параметры стабилизировались. Программа проверяет активные маршруты и привязку к адаптерам.",
    "VPN restarted": "VPN перезапущен",
    "The routing engine restarted after a network change. Check the current ping and exit address.":
        "После изменения сети программа перезапустила маршрутизацию. Проверьте текущий пинг и адрес выхода.",
    "VPN adapter missing": "Нет адаптера VPN",
    "The selected external VPN adapter is missing. Start the external client in TUN mode or review the adapter settings.":
        "Выбранный внешний адаптер VPN недоступен. Запустите внешний клиент в режиме TUN или проверьте настройки адаптера.",
    "Routing helper stopped": "Помощник VPN остановился",
    "The VPN helper is no longer running. Check the log and click Retry on the VPN card.":
        "Помощник VPN остановился. Проверьте журнал и нажмите «Повторить» на карточке VPN.",
    "VPN could not start": "Ошибка запуска VPN",
    "The routing engine did not start. Check the error on the VPN card and the latest log entries.":
        "Ядро маршрутизации не запустилось. Посмотрите ошибку на карточке VPN и последние записи в журнале.",
    "Approval required": "Нужны права администратора",
    "Recovery could not start the routing helper automatically. Click Retry and approve the Windows prompt.":
        "Автоматически запустить помощник не удалось. Нажмите «Повторить» и подтвердите запрос Windows.",
    "Reconnecting personal server": "Перезапуск туннеля",
    "Three checks failed on the personal tunnel after the network changed. The client requested a restart.":
        "После смены сети личный туннель не прошёл три проверки. Программа запросила переподключение.",
    "No matching VPN server": "Нет подходящего VPN-сервера",
    "Review the selected server, country filter and subscription. There are no matching candidates for the main VPN.":
        "Проверьте выбранный сервер, фильтр страны и подписку. Для основного VPN нет подходящих серверов.",
    "Backup control unavailable": "Нет связи с ядром VPN",
    "Three local control requests failed. The state of the remote servers is unknown. Check the VPN log.":
        "Три запроса к локальному ядру завершились ошибкой. Состояние удалённых серверов неизвестно. Проверьте журнал VPN.",
    "The request timed out.": "Время ожидания ответа истекло.",
    "A hostname lookup failed. Check DNS settings.":
        "Не удалось определить адрес по имени. Проверьте настройки DNS.",
    "The connection was refused. Check the local proxy and the VPN engine.":
        "В подключении отказано. Проверьте локальный прокси и ядро VPN.",
    "The connection was closed unexpectedly.": "Соединение было неожиданно закрыто.",
    "The TLS handshake failed. Check the system clock and certificates.":
        "Ошибка TLS. Проверьте системное время и сертификаты.",
    "Windows reports the network or host is unreachable.":
        "Windows сообщает, что сеть или узел недоступны.",
    "The test address returned an HTTP error.": "Проверочный адрес вернул ошибку HTTP.",
    "The precise cause is unknown.": "Точную причину определить не удалось.",
    "Backups…": "Резерв…",
    "Backup VPN servers": "Резервные VPN-серверы",
    "Switch only to the servers you choose": "Переключаться только на выбранные серверы",
    "Primary server": "Основной сервер",
    "Primary · {name}": "Основной · {name}",
    "First backup": "Первый резерв",
    "Second backup": "Второй резерв",
    "No backup": "Без резерва",
    "After three failed HTTPS checks, new connections use the first responding backup. "
    "A stable primary is preferred again after at least a minute.":
        "После трёх неудачных проверок HTTPS подряд новые соединения пойдут через первый доступный резерв. "
        "Вернёмся на основной сервер не раньше чем через минуту и только после двух успешных проверок.",
    "Only manual selections and pinned profiles use these backups. Automatic selection keeps "
    "its own pool. Saving changes to an active route can briefly reconnect the VPN.":
        "Резерв действует при ручном выборе сервера и в профилях с закреплённым сервером. "
        "У автовыбора свой набор серверов. Изменение активного правила может ненадолго прервать связь.",
    "Clear backups": "Убрать резерв",
    "Used by · {profiles}": "Используют · {profiles}",
    "Applies when this server is selected manually or assigned to a profile.":
        "Правило сработает, когда вы выберете этот сервер вручную или закрепите за профилем.",
    "Backup in use · {name}": "Включён резерв · {name}",
    "Backup · {name}": "Резерв · {name}",
    "Back on the primary server · {name}": "Возврат на основной сервер · {name}",
    "Backup rules · {n}": "Правил резерва · {n}",
    "Select a VPN server from the list.": "Выберите VPN-сервер из списка.",
    "Choose different servers. Fill the first backup before the second.":
        "Выберите разные серверы. Сначала укажите первый резерв.",
    "The server list changed. Reopen backups and select available servers.":
        "Список серверов изменился. Откройте резерв заново и выберите доступные серверы.",
    "Restore active connections after sleep or network changes":
        "Восстанавливать активные подключения после сна или смены сети",
    "Click Retry to restart the VPN with admin rights.":
        "Нажмите «Повторить» и подтвердите запрос прав администратора для запуска VPN.",
    "VPN on backup": "VPN на резерве",
    "Backup VPN": "Резерв VPN",
    "No server responded": "Серверы не отвечают",
    "The primary and backups failed the check. Retrying…":
        "Основной сервер и резервы не ответили на проверку. Пробуем снова…",
    "If this server fails, the selected backups will be used.":
        "При сбое этого сервера профиль перейдёт на выбранный резерв.",
    "Network monitor": "Мониторинг сети",
    "My server": "Свой сервер",
    "{n} active": "Активных · {n}",
    "List contents": "Состав списка",
    "Overview layout": "Вид обзора",
    "Choose the layout. Auto shows both controls when a personal server is configured.":
        "Выберите вид обзора. В авторежиме обе карточки видны, если настроен свой сервер.",
    "Layout · Auto": "Вид · Авто",
    "VPN and network": "VPN и сеть",
    "Server and VPN": "Сервер и VPN",
    "Active profiles · {n}    /    Default route · {route}": "Включено профилей · {n}    /    Остальной трафик · {route}",
    "Online now": "Сейчас в сети",
    "Monitor →": "Мониторинг →",
    "All routes · {n} →": "Все маршруты · {n} →",
    "Waiting for data": "Ожидаем данные",
    "Connections · {n}": "Подключений · {n}",
    "Connect the VPN to see active routes and traffic. You can already check the rules below.":
        "Подключите VPN, чтобы увидеть активные маршруты и трафик. Проверить правила ниже можно уже сейчас.",
    "No active connections yet. Open a site or an app.": "Активных подключений пока нет. Откройте сайт или программу.",
    "Active connections and latest ping. Open the monitor for additional probes.":
        "Число подключений и последний пинг. Для дополнительных замеров откройте мониторинг.",
    "Check route": "Проверить маршрут",
    "Verified at {time}": "Проверено · {time}",
    "Network check failed": "ошибка сети",
    "Invalid check response": "некорректный ответ",
    "The personal server route is blocked while disconnected.":
        "Маршрут через ваш сервер заблокирован, пока сервер отключён.",
    "Last verified · {ip} · {time}": "Последний IP · {ip} · {time}",
    "Last verified IP · {ip}": "Последний IP · {ip}",
    "Status and paths": "Состояние и пути",
    "player.exe or full path": "player.exe или полный путь",
    "Website or IP": "Сайт или IP",
    "By TUN rules": "По правилам TUN",
    "Live connections": "Сейчас в сети",
    "Checking rules…": "Проверяем правила…",
    "Enter a program, a site or both. The check uses local rules without opening the site.":
        "Укажите программу, сайт или оба значения. Проверка выполняется локально, сайт не откроется.",
    "Matching connections will appear here.": "Здесь появятся подходящие подключения.",
    "Could not check the rules. Press Enter to retry.": "Не удалось проверить правила. Нажмите Enter для повтора.",
    "Enter an .exe name or its full path.": "Введите имя файла .exe или полный путь к нему.",
    "Enter a domain, web address or IP without credentials.": "Введите домен, ссылку или IP без логина и пароля.",
    "«{name}» matches {rule}.": "Профиль «{name}» подходит по правилу {rule}.",
    "No profile matched. The default route applies.": "Совпадений нет. Действует маршрут по умолчанию.",
    "Local addresses go direct before profile rules.": "Локальные адреса идут напрямую до проверки профилей.",
    "TUN rejects public IPv6 before checking profiles.": "TUN блокирует публичный IPv6 до проверки профилей.",
    "This address belongs to your own server.": "Это адрес вашего сервера. Для него действует отдельный маршрут.",
    "The assigned server is unavailable.": "Выбранный сервер недоступен.",
    "Your personal server is unavailable in TUN.": "Ваш сервер недоступен в TUN.",
    "No main VPN route is available.": "Основной маршрут VPN недоступен.",
    "This is a FakeIP address. Enter the original domain.": "Это адрес FakeIP. Введите исходный домен.",
    "VPN server · {name}": "Сервер VPN · {name}",
    "Takes priority over «{name}».": "Приоритет выше, чем у профиля «{name}».",
    "Apps using PAC may use your personal server instead.":
        "Программы с поддержкой PAC могут пойти через ваш сервер.",
    "Incomplete check. Unreadable lists · {lists}": "Проверка неполная. Не удалось прочитать списки · {lists}",
    "IP rules may also apply. Check the destination IP separately.":
        "Возможны совпадения по IP. Проверьте адрес назначения отдельно.",
    "Enter the full path to check folder and path rules.":
        "Для проверки правил папок и путей укажите полный путь к программе.",
    "Last seen at {time} · {path}": "Последнее в {time} · {path}",
    "Active · {n}   →   {path}": "Активных · {n}   →   {path}",
    "TUN is off. Only a forecast is shown.": "TUN отключён. Показан только прогноз.",
    "Waiting for fresh connection data.": "Ожидаем свежие данные о подключениях.",
    "Clear route filter": "Снять фильтр маршрута",
    "The live route differs. Check when the connection started and which rule matched.":
        "Маршрут отличается от прогноза. Проверьте правило и время открытия соединения.",
    "Route": "Маршрут",
    "Used by": "Назначение",
    "Active": "Активных",
    "↓ Receive": "↓ Приём",
    "↑ Send": "↑ Отдача",
    "Show connections": "Подключения",
    "Main VPN": "Основной VPN",
    "Personal server": "Ваш сервер",
    "Auto selection": "Автовыбор",
    "Missing server": "Сервер недоступен",
    "Outside VPN": "Вне VPN",
    "Now": "0:00",
    "Waiting for the first probe": "Ожидаем первый замер задержки",
    "Your server is disconnected": "Ваш сервер отключён",
    "Choose an available server in the profile or VPN settings.":
        "Выберите доступный сервер в профиле или в настройках VPN.",
    "Direct traffic is not probed. Select a VPN or server row for latency.":
        "Для прямого трафика пинг не измеряется. Выберите строку VPN или вашего сервера.",
    "Median {delay}   ·   Unanswered {missed}/{total}": "Медиана {delay}   ·   Без ответа {missed} из {total}",
    "{name}   ·   Ping, ms   ·   5 min": "{name}   ·   Пинг, мс   ·   5 мин",
    "Current TUN traffic. Main paths are checked every 5 s. Automatic failover checks "
    "continue when the monitor is closed.":
        "Скорость по текущему трафику TUN. Основные маршруты проверяются каждые 5 с. "
        "Проверки для перехода на резерв продолжаются и после закрытия монитора.",
    "Details…": "Подробнее…",
    "Overlaps · {n}": "Пересечения · {n}",
    "Another profile takes priority for {entry}. See Overlaps.":
        "Для «{entry}» приоритет у другого профиля. Откройте «Пересечения».",
    "Show which rules take priority": "Показать, какие правила сработают первыми",
    "Overlaps: {n} · {entry} → {route} ({name})": "Пересечений {n} · {entry} → {route} ({name})",
    "Overlapping rules": "Пересечения правил",
    "Only the first matching route applies. You can keep a deliberate exception.":
        "Сработает первое подходящее правило. Если вы создали исключение намеренно, его можно оставить.",
    "Showing the first 300 of {n} overlaps": "Показаны первые 300 пересечений из {n}",
    "Overlapping entry": "Совпадение",
    "Takes priority": "Сработает",
    "Overridden here": "Не сработает здесь",
    "«{a}» matches {x} before «{b}» matches {y}.":
        "Правило «{x}» профиля «{a}» сработает раньше правила «{y}» профиля «{b}».",
    "Block → direct → personal server → pinned VPN → main VPN. Earlier pins win.":
        "Блокировка → напрямую → ваш сервер → VPN профиля → основной VPN. "
        "Среди профилей с выбранным сервером приоритет у первого в списке.",
    "Checks explicit TUN entries and repeated list names. List contents and PAC are separate.":
        "Проверяются явные правила TUN и одинаковые названия списков. Содержимое списков и PAC не сравниваются.",
    "Edit «{name}»": "Изменить «{name}»",
    "Edit profile…": "Изменить профиль…",
    "Add VPN servers to start monitoring.": "Добавьте серверы VPN для мониторинга.",
    "Connect the VPN to start monitoring.": "Подключите VPN, чтобы увидеть задержку и активные подключения.",
    "VPN connections across all servers": "VPN-подключения всех серверов",
    "Connections for {name}": "Подключения через «{name}»",
    "VPN is not connected": "VPN не подключён",
    "Back to editing": "К редактированию",
    "Review the overlap. Save again to keep both profiles.":
        "Проверьте пересечение. Чтобы оставить оба правила, ещё раз нажмите «Сохранить».",
    "Hide details": "Скрыть подробности",
    "Show details": "Показать подробности",
    "Domains": "Домены",
    "Subnets": "Подсети",
    "Filter by domain or subnet": "Фильтр по домену или подсети",
    "List not downloaded yet": "Список ещё не скачан",
    "No lists in this profile": "В профиле нет готовых списков",
    "Loading list…": "Загрузка списка…",
    "Could not read the cached list": "Не удалось прочитать скачанный список",
    "Showing {shown} of {total} matches": "Показано совпадений: {shown} из {total}",
    "Last 5 minutes. Speed is observed TUN traffic. Stability uses HTTPS probes every 5 seconds.": "Последние 5 минут. Скорость по трафику TUN. Стабильность измеряется HTTPS-запросами каждые 5 секунд.",
    "Waiting for TUN traffic data": "Ожидание данных о трафике TUN",
    "TUN is off": "TUN отключён",
    "{name}: median {delay}, unanswered {missed}/{total}": "{name}: медиана {delay}, без ответа {missed}/{total}",
    "No response": "Нет ответа",
    # general
    "Overview": "Обзор",
    "ms": "мс",
    "Chosen sites and apps go through your server, everything else stays as is":
        "Выбранные сайты и приложения идут через ваш сервер, остальное — как обычно",
    "Check exit": "Проверить выход",
    "Reconnect": "Переподключить",
    "Check now": "Проверить сейчас",
    "Settings…": "Настройки…",
    "Log": "Журнал",
    "Open": "Открыть",
    "Quit": "Выход",
    "Cancel": "Отмена",
    "Save": "Сохранить",
    "Close": "Закрыть",
    "Delete": "Удалить",
    "OK": "Понятно",
    "Minimize": "Свернуть",
    "Maximize": "Развернуть",
    "Restore": "Вернуть как было",
    # hero
    "Everything goes through your server": "Всё идёт через ваш сервер",
    "No profiles turned on": "Ни один профиль не включён",
    "Checking the exit…": "Проверяю выход…",
    "VPN is off": "VPN выключен",
    "No connection to the server": "Нет связи с сервером",
    "Exit is not your server": "Выход не через ваш сервер",
    "Something goes around the tunnel": "Что-то идёт мимо туннеля",
    "Server is not set up yet": "Сервер ещё не настроен",
    "expected exit: {ip}": "ожидаемый выход: {ip}",
    "tunnel up {ago}": "туннель поднят {ago}",
    "checked {ago}": "проверено {ago}",
    "checking…": "проверяю…",
    "tunnel is down": "туннель не поднят",
    "{n} s ago": "{n} с назад",
    "{n} min ago": "{n} мин назад",
    "{h} h {m} min ago": "{h} ч {m} мин назад",
    # status card
    "Status": "Состояние",
    "SSH tunnel": "SSH-туннель",
    "Proxy on server": "Прокси на сервере",
    "PAC file": "PAC-файл",
    "on ({name})": "включён ({name})",
    "not found — turn your VPN on": "не найден — включите VPN",
    "connected": "подключён",
    "no connection, retrying…": "нет связи, переподключаюсь…",
    "answers on :{port}": "отвечает на :{port}",
    "error: {err}": "ошибка: {err}",
    "served on :{port}": "раздаётся на :{port}",
    "port does not answer": "порт не отвечает",
    "off in Windows": "выключен в Windows",
    "no profiles on": "профили выключены",
    # profiles card
    "Profiles": "Профили",
    "Add profile…": "Добавить профиль…",
    "Edit…": "Изменить…",
    "{n} domains": "доменов: {n}",
    "not running": "не запущено",
    "through the tunnel": "через туннель",
    "goes direct, around the tunnel": "идёт напрямую, мимо туннеля",
    "partly direct, around the tunnel": "частично напрямую, мимо туннеля",
    "running · no connections yet": "запущено · пока без соединений",
    "running · profile is off": "запущено · профиль выключен",
    "goes direct · profile is off": "идёт напрямую · профиль выключен",
    " · {n} processes": " · процессов: {n}",
    "Start with Windows": "Запускать вместе с Windows",
    "Turn a profile on to send its sites through your server.":
        "Включите профиль — его сайты пойдут через ваш сервер.",
    "Claude Code picks the change up in new sessions.": "Claude Code подхватит изменение в новых сессиях.",
    # problems
    "VPN is off: turn it on, the server is reachable only through it.":
        "VPN выключен: включите его, до сервера можно достучаться только через него.",
    "No connection to the server: the SSH tunnel does not come up.":
        "Нет связи с сервером: SSH-туннель не поднимается.",
    "The tunnel is up, but the exit is not your server ({ip}).":
        "Туннель есть, но выход не через ваш сервер ({ip}).",
    "{app} talks to {profile} directly, around your server.":
        "{app} ходит к {profile} напрямую, мимо вашего сервера.",
    " Restart it if you turned the profile on just now.": " Перезапустите его, если только что включили профиль.",
    "{app} goes direct: the {profile} profile is off.": "{app} идёт напрямую: профиль {profile} выключен.",
    "{apps} started, but {problem}": "Запущено {apps}, но {problem}",
    # settings / setup
    "Server": "Сервер",
    "Server (IP, user@host or ~/.ssh/config alias)": "Сервер (IP, user@host или алиас из ~/.ssh/config)",
    "SSH port": "Порт SSH",
    "SSH key file": "Файл SSH-ключа",
    "Proxy port on the server": "Порт прокси на сервере",
    "Proxy port on this PC": "Порт прокси на этом ПК",
    "PAC file port": "Порт PAC-файла",
    "Language": "Язык",
    "Warn when the VPN is off": "Предупреждать, если VPN выключен",
    "VPN adapter (regular expression)": "VPN-адаптер (регулярное выражение)",
    "Only needed if your server is reachable only through a VPN.":
        "Нужно, только если ваш сервер доступен лишь через VPN.",
    "Check connection": "Проверить связь",
    "Install proxy on the server": "Установить прокси на сервер",
    "Checking…": "Проверяю…",
    "Installing…": "Устанавливаю…",
    "Set up the server": "Настроить сервер",
    "Set up": "Настроить",
    "XmelTunnel needs a Linux server you can reach over SSH with a key.":
        "Нужен Linux-сервер, на который вы заходите по SSH-ключу.",
    "The proxy listens only inside the server, nothing new is opened to the internet.":
        "Прокси слушает только внутри сервера, наружу ничего нового не открывается.",
    "SSH works, the proxy answers. Exit IP: {ip}": "SSH работает, прокси отвечает. IP выхода: {ip}",
    "SSH works, but there is no proxy on port {port}. Press «Install proxy on the server».":
        "SSH работает, но прокси на порту {port} нет. Нажмите «Установить прокси на сервер».",
    "SSH failed: {err}": "Не удалось подключиться по SSH: {err}",
    "Proxy installed and answers. Exit IP: {ip}": "Прокси установлен и отвечает. IP выхода: {ip}",
    "Install failed: {err}": "Установка не удалась: {err}",
    "Server: IP, user@host or an alias from ~/.ssh/config.": "Сервер: IP, user@host или алиас из ~/.ssh/config.",
    "{field}: a number from 1 to 65535.": "{field}: число от 1 до 65535.",
    "SSH key: file not found ({path}).": "Ключ SSH: файл не найден ({path}).",
    "The two local ports must differ.": "Локальные порты не должны совпадать.",
    "Settings": "Настройки",
    # profile editor
    "Profile": "Профиль",
    "New profile": "Новый профиль",
    "Name": "Название",
    "Domains (one per line, subdomains included)": "Домены (по одному в строке, поддомены включаются)",
    "Start from a preset": "Шаблон",
    "Empty": "Пустой",
    "Not domains: {items}": "Не похоже на домены: {items}",
    "Add at least one domain.": "Добавьте хотя бы один домен.",
    "Watched apps": "Отслеживаемые приложения",
    "none — leaks are not checked for this profile": "нет — утечки для этого профиля не проверяются",
    "Delete profile «{name}»?": "Удалить профиль «{name}»?",
    "My sites": "Мои сайты",
    # tray / quit
    "Profile «{name}»": "Профиль «{name}»",
    "While XmelTunnel is closed, nobody serves the PAC file and Windows sends apps directly, "
    "around your server.\n\nQuit anyway?":
        "Пока XmelTunnel закрыт, PAC-файл никто не раздаёт, и Windows пустит приложения напрямую, "
        "мимо вашего сервера.\n\nВсё равно выйти?",
    "XmelTunnel keeps working in the tray.": "XmelTunnel продолжает работать в трее.",
    # removal
    "Remove from this PC…": "Удалить с этого ПК…",
    REMOVE_EN:
        "XmelTunnel вернёт всё, что менял на этом ПК:\n"
        "• адрес PAC в настройках прокси Windows (вернётся прежний)\n"
        "• прокси Claude Code в ~/.claude/settings.json\n"
        "• автозапуск\n"
        "• свои настройки и журнал\n\n"
        "Сервер не трогается. После этого просто удалите XmelTunnel.exe.\n\nПродолжить?",
    "Done. XmelTunnel has removed its traces and will close now. Delete XmelTunnel.exe yourself.":
        "Готово: XmelTunnel убрал за собой следы и сейчас закроется. Сам XmelTunnel.exe удалите вручную.",
    "Remove": "Удалить",
    # routing mode
    "Routing mode": "Режим маршрутов",
    "Lists…": "Списки…",
    "Retry": "Повторить",
    "Check": "Проверить",
    "Direct": "Напрямую",
    "Through the VPN": "Через VPN",
    "Through your server": "Через ваш сервер",
    "no answer ({err})": "нет ответа ({err})",
    "not installed": "не установлен",
    "Downloading sing-box… {pct}%": "Скачиваю sing-box… {pct}%",
    "Starting… confirm the admin rights request": "Запускаю… подтвердите запрос прав администратора",
    "On: everything direct, the lists through the VPN ({vpn}) and your server.":
        "Включён: всё напрямую, списки — через VPN ({vpn}) и ваш сервер.",
    "Off. Turn on to send the whole PC direct and only the listed programs and sites "
    "through the VPN or your server. Needs admin rights.":
        "Выключен. Включите, и весь ПК пойдёт напрямую, а через VPN или ваш сервер — только программы "
        "и сайты из списков. Нужны права администратора.",
    "Could not download sing-box: {err}": "Не удалось скачать sing-box: {err}",
    "Normal network adapter not found.": "Не нашёл обычный сетевой адаптер.",
    "VPN is off: turn it on (TUN mode) and press Retry.":
        "VPN выключен: включите его (режим TUN) и нажмите «Повторить».",
    "Your server part is not installed: Lists… → Install on the server.":
        "Серверная часть не установлена: «Списки…» → «Установить на сервер».",
    "Admin rights were not given.": "Права администратора не выданы.",
    "sing-box did not start": "sing-box не запустился",
    "stopped": "остановлен",
    "VPN disconnected: {err}": "VPN отключился: {err}",
    "The VPN disconnects together with XmelTunnel.\n\nQuit anyway?":
        "VPN отключится вместе с XmelTunnel.\n\nВсё равно выйти?",
    "The whole PC goes direct, through your normal connection. Only what is listed goes "
    "through the VPN or through your server. One entry per line: a program (name.exe), "
    "a folder (every program inside it), a domain (subdomains included) or an IP/subnet. "
    "Programs and folders are more reliable than domains: all their traffic goes, "
    "including voice and game UDP. # starts a comment.":
        "Весь ПК идёт напрямую, через обычный интернет. Через VPN или ваш сервер идёт только то, "
        "что в списках. Одна запись в строке: программа (имя.exe), папка (все программы в ней), "
        "домен (поддомены включаются) или IP/подсеть. Программы и папки надёжнее доменов: идёт весь "
        "их трафик, включая голос и UDP игр. # — комментарий.",
    "Your VPN client must be on, in TUN mode.": "VPN-клиент должен быть включён в режиме TUN.",
    "Over the VPN, then out from your server.": "Через VPN, а дальше — выход с вашего сервера.",
    "Shadowsocks port on the server": "Порт Shadowsocks на сервере",
    "Install on the server": "Установить на сервер",
    "installed": "установлен",
    "not installed — needed only for the «through your server» list":
        "не установлен — нужен только для списка «через ваш сервер»",
    "Installing… (up to a few minutes)": "Устанавливаю… (до нескольких минут)",
    "Not understood: {items}": "Не понял: {items}",
    "Shadowsocks is installed on port {port}. If your hosting has its own firewall "
    "in the control panel, open TCP and UDP {port} there.":
        "Shadowsocks установлен на порт {port}. Если у хостинга есть свой файрвол в панели управления, "
        "откройте там TCP и UDP {port}.",
    # updates
    "Version {v} is available. Open XmelTunnel to update.": "Вышла версия {v}. Откройте XmelTunnel, чтобы обновиться.",
    "Could not download the update: {err}": "Не удалось скачать обновление: {err}",
    "Could not install the update: {err}": "Не удалось установить обновление: {err}",
    "Connecting the VPN will ask for admin rights again after the restart.":
        "После перезапуска подключение VPN снова попросит права администратора.",
    "Update": "Обновить",
    "Update XmelTunnel to {v}? It downloads from GitHub, checks the checksum and restarts.":
        "Обновить XmelTunnel до {v}? Новая версия скачается с GitHub, проверится по контрольной сумме, "
        "и программа перезапустится.",
    "Downloading the update… {pct}%": "Скачиваю обновление… {pct}%",
    "Installing the update…": "Устанавливаю обновление…",
    "Update to {v}": "Обновить до {v}",
    "Checking for updates…": "Проверяю обновления…",
    "Update check failed — retry": "Не удалось проверить обновления — повторить",
    "Up to date": "Последняя версия",
    "Check for updates": "Проверить обновления",
    "Check for updates automatically": "Проверять обновления автоматически",
    # routing lists
    "Your normal connection.": "Ваш обычный интернет.",
    "One entry per line: a program (name.exe), a folder (every program inside it), a domain "
    "(subdomains included) or an IP/subnet. Programs and folders are more reliable than "
    "domains: all their traffic goes, including voice and game UDP. If an entry is in several "
    "lists, the leftmost wins. # starts a comment.":
        "Одна запись в строке: программа (имя.exe), папка (все программы в ней), домен (поддомены включаются) "
        "или IP/подсеть. Программы и папки надёжнее доменов: идёт весь их трафик, включая голос и UDP игр. "
        "Если запись есть в нескольких списках, побеждает левый. # — комментарий.",
    "Everything else goes": "Всё остальное идёт",
    "+ Program…": "+ Программа…",
    "+ Folder…": "+ Папка…",
    "+ Running…": "+ Запущенная…",
    "Choose a program": "Выберите программу",
    "Programs (*.exe)": "Программы (*.exe)",
    "Choose a folder: every program inside it": "Выберите папку: пойдут все программы в ней",
    "nothing found": "ничего не найдено",
    "direct": "напрямую",
    "through the VPN": "через VPN",
    "through your server": "через ваш сервер",
    "On: everything not listed goes {where}; VPN adapter: {vpn}.":
        "Включён: всё, чего нет в списках, идёт {where}; адаптер VPN: {vpn}.",
    # settings: app tab
    "Server": "Сервер",
    "App": "Программа",
    "As in Windows": "Как в Windows",
    "Dark": "Тёмная",
    "Light": "Светлая",
    "Theme": "Тема",
    "Interface scale": "Масштаб интерфейса",
    "Language and scale apply after a restart.": "Язык и масштаб применяются после перезапуска.",
    "Start and connection": "Запуск и подключение",
    "Start minimized to the tray": "Запускать свёрнутым в трей",
    "Connect the VPN at start if it was connected": "Подключать VPN при запуске, если он был подключён",
    "The close button hides to the tray (otherwise it quits)": "Крестик сворачивает в трей (иначе — закрывает программу)",
    "Show notifications": "Показывать уведомления",
    "The SSH tunnel always connects by itself while XmelTunnel runs.":
        "SSH-туннель подключается сам, пока XmelTunnel запущен.",
    # first run / no server
    "Profiles need your server: set it up in Settings.": "Профилям нужен ваш сервер: настройте его в «Настройках».",
    "Working without a server": "Работаю без сервера",
    "Profiles need it; the VPN works without it.": "Он нужен профилям; VPN работает и без него.",
    "no server": "без сервера",
    "latest": "последняя версия",
    "could not check for updates": "не удалось проверить обновления",
    "Update check failed: {err}": "Не удалось проверить обновления: {err}",
    "Quick start": "Быстрый старт",
    "Reset traffic": "Сбросить трафик",
    "Start counting traffic from zero: on every path and every server.":
        "Начать счёт трафика с нуля — на всех путях и серверах.",
    "Reset the traffic counters of all paths and servers?":
        "Сбросить счётчики трафика всех путей и серверов?",
    "Quick start…": "Быстрый старт…",
    "The first-run window again: set up a server, a subscription or the first profile.":
        "Окно первого запуска: настроить сервер, подписку или первый профиль.",
    "Welcome to XmelTunnel": "Добро пожаловать в XmelTunnel",
    "Pick what to start with. Both can be used together, and everything can be changed later in Settings.":
        "Выберите, с чего начать. Можно пользоваться и тем, и другим сразу, а поменять всё можно потом в настройках.",
    "Routing on top of my VPN": "Маршруты поверх моего VPN",
    "Your VPN client (Happ, v2rayN, WireGuard…) stays on. XmelTunnel decides what goes direct, "
    "what through the VPN and what through your server. No server needed.":
        "Ваш VPN-клиент (Happ, v2rayN, WireGuard…) остаётся включённым, а XmelTunnel решает, что идёт напрямую, "
        "что через VPN, а что через ваш сервер. Свой сервер не обязателен.",
    "My server for chosen sites": "Свой сервер для выбранных сайтов",
    "Chosen sites and apps (Claude, ChatGPT…) go through your own Linux server over SSH. "
    "Needs a server you reach with an SSH key.":
        "Выбранные сайты и приложения (Claude, ChatGPT…) идут через ваш Linux-сервер по SSH. "
        "Нужен сервер, на который вы заходите по SSH-ключу.",
    "Set up": "Настроить",
    "Later": "Позже",
    # small UI fixes
    "VPN adapter": "Адаптер VPN",
    "Automatically (Happ, v2rayN, WireGuard, Amnezia…)": "Автоматически (Happ, v2rayN, WireGuard, Amnezia…)",
    "Own rule: {rule}": "Своё правило: {rule}",
    "Hide apps": "Скрыть приложения",
    "Show apps": "Показать приложения",
    "Server: {host}": "Сервер: {host}",
    "Server: not set up": "Сервер: не настроен",
    "SSH: {server}, local proxy 127.0.0.1:{port}. Click to open Settings.":
        "SSH: {server}, локальный прокси 127.0.0.1:{port}. Нажмите, чтобы открыть настройки.",
    "Click to set up a server in Settings.": "Нажмите, чтобы настроить сервер в настройках.",
    "Restarting with the new settings…": "Перезапускаю с новыми настройками…",
    # unified profiles
    "Profiles decide what goes through your server, the VPN or direct":
        "Профили решают, что идёт через ваш сервер, через VPN или напрямую",
    "For the VPN": "Для VPN",
    "Programs, folders and subnets of «through your server» profiles go by Shadowsocks: "
    "install it once. Sites work without it.":
        "Программы, папки и подсети из профилей «через ваш сервер» идут по Shadowsocks: установите его один раз. "
        "Сайтам он не нужен.",
    "Goes": "Куда идёт",
    "What goes": "Что идёт",
    "One entry per line: a site (subdomains included), a program (name.exe), a folder "
    "(every program inside it) or an IP/subnet. # starts a comment.":
        "Одна запись в строке: сайт (поддомены включаются), программа (имя.exe), папка (все программы в ней) "
        "или IP/подсеть. # — комментарий.",
    "Works while the VPN is connected.": "Работает, пока VPN подключён.",
    "Sites go through your server always; programs, folders and subnets — while the VPN is connected.":
        "Сайты идут через ваш сервер всегда, а программы, папки и подсети — пока VPN подключён.",
    "Sites go through your server always, no admin rights needed.":
        "Сайты идут через ваш сервер всегда, права администратора не нужны.",
    "Add at least one site, program or folder.": "Добавьте хотя бы один сайт, программу или папку.",
    "Often blocked": "Часто блокируемое",
    "No profiles go through your server": "Через ваш сервер профили не идут",
    "sites: {n}": "сайтов: {n}",
    "programs: {n}": "программ: {n}",
    "subnets: {n}": "подсетей: {n}",
    "Part of this profile works only while the VPN is connected.":
        "Часть этого профиля работает, только пока VPN подключён.",
    "Everything else": "Всё остальное",
    "On: profiles decide, everything else goes {where}; VPN adapter: {vpn}.":
        "Включён: решают профили, всё остальное идёт {where}; адаптер VPN: {vpn}.",
    "Off. Turn on to route the whole PC by the profiles: programs, folders and sites go through "
    "the VPN, your server or direct. Needs admin rights.":
        "Выключен. Включите, и весь ПК пойдёт по профилям: программы, папки и сайты — через VPN, ваш сервер "
        "или напрямую. Нужны права администратора.",
    "A profile that is on sends its sites and programs where it says.":
        "Включённый профиль отправляет свои сайты и программы туда, куда указано.",
    # start without UAC
    "Do not ask for admin rights every time the VPN connects":
        "Не спрашивать права администратора при каждом подключении VPN",
    "«Do not ask»: Windows asks once now and registers the «XmelTunnel Routing» task in the Task "
    "Scheduler. Keep in mind that any program running as you can then connect the VPN "
    "with admin rights too.":
        "«Не спрашивать»: Windows спросит один раз сейчас, и в Планировщике заданий появится задача "
        "«XmelTunnel Routing». Учтите: тогда любая программа, запущенная от вашего имени, тоже сможет "
        "подключать VPN с правами администратора.",
    "Waiting for the admin rights prompt…": "Жду подтверждения прав администратора…",
    "Windows did not confirm the change (admin rights were not given?).":
        "Windows не подтвердила изменение (права администратора не выданы?).",
    # server through the VPN
    "My server is reachable only through the VPN": "Мой сервер доступен только через VPN",
    "Turn on if your server is blocked where you are: XmelTunnel then connects to it through "
    "the VPN adapter and warns you when the VPN is off.":
        "Включите, если ваш сервер заблокирован там, где вы находитесь: XmelTunnel будет подключаться к нему "
        "через адаптер VPN и предупредит, если VPN выключен.",
    # overview 2: two hero cards
    "Profiles need your server": "Профилям нужен ваш сервер",
    "Server is not set up": "Сервер не настроен",
    "Something goes around your server": "Что-то идёт мимо вашего сервера",
    "Server is connected": "Сервер подключён",
    "Your server": "Ваш сервер",
    "Server": "Сервер",
    "Routing works": "Маршруты работают",
    "Not every path answers": "Не все пути отвечают",
    "Profiles decide, everything else goes {where}. VPN adapter: {vpn}.":
        "Решают профили, всё остальное идёт {where}. Адаптер VPN: {vpn}.",
    "Starting the routing mode…": "Запускаю режим маршрутов…",
    "The routing mode did not start": "Режим маршрутов не запустился",
    "Routing mode is off": "Режим маршрутов выключен",
    "Turn it on to route the whole PC by the profiles: programs, folders and sites go through "
    "the VPN, your server or direct. Needs admin rights.":
        "Включите, и весь ПК пойдёт по профилям: программы, папки и сайты — через VPN, ваш сервер или напрямую. "
        "Нужны права администратора.",
    "Everything not in a profile": "Всё, чего нет в профилях",
    "VPN and routing": "VPN и маршруты",
    "Works while the VPN is connected; otherwise the rest goes as Windows decides.":
        "Работает, пока VPN подключён; иначе остальное идёт так, как решает Windows.",
    "Sites of «through your server» profiles go through it. The VPN works without it.":
        "Через него идут сайты профилей «через ваш сервер». VPN работает и без него.",
    "latest version": "последняя версия",
    # built-in VPN client
    "VPN servers": "Серверы VPN",
    "Country": "Страна",
    "Protocol": "Протокол",
    "Latency": "Задержка",
    "Real exit": "Реальный выход",
    "Subscription": "Подписка",
    "never": "никогда",
    "just now": "только что",
    "{h} h ago": "{h} ч назад",
    "A subscription link (https://…) or server links (vless://, vmess://, trojan://, ss://, hy2://, tuic://, anytls://, naive+https://, wireguard://)":
        "Ссылка подписки (https://…) или ссылки серверов (vless://, vmess://, trojan://, ss://, hy2://, tuic://, anytls://, naive+https://, wireguard://)",
    "Add": "Добавить",
    "Search by name or address": "Поиск по названию или адресу",
    "All protocols": "Все протоколы",
    "All countries": "Все страны",
    "Only working": "Только рабочие",
    "Check shown": "Проверить показанные",
    "Delete selected": "Удалить выбранные",
    "Use the selected one": "Использовать выбранный",
    "added by hand": "добавлен вручную",
    "The name says {a}, but traffic really exits in {b}.": "В названии {a}, но трафик на самом деле выходит в {b}.",
    "{used:.1f} of {total:.0f} GB": "{used:.1f} из {total:.0f} ГБ",
    "until {date}": "до {date}",
    "servers: {n}": "серверов: {n}",
    "Automatically: fastest in {country}": "Автоматически: самый быстрый ({country})",
    "Automatically: the fastest": "Автоматически: самый быстрый",
    "automatically, the fastest": "автоматически, самый быстрый",
    "automatically, the fastest in {country}": "автоматически, самый быстрый ({country})",
    "Servers: {n}, shown: {m}": "Серверов: {n}, показано: {m}",
    "In use: {name}": "Используется: {name}",
    "Checking… {done} of {total}": "Проверяю… {done} из {total}",
    "Updating subscriptions…": "Обновляю подписки…",
    "Check failed: {err}": "Проверка не удалась: {err}",
    "Subscription added, loading its servers…": "Подписка добавлена, загружаю её серверы…",
    "Servers added: {n}.": "Добавлено серверов: {n}.",
    "Delete the selected servers: {n}?": "Удалить выбранные серверы ({n})?",
    "Delete the subscription and its servers?": "Удалить подписку и её серверы?",
    "Your VPN client (Happ, v2rayN…)": "Ваш VPN-клиент (Happ, v2rayN…)",
    "XmelTunnel servers": "Серверы XmelTunnel",
    "Servers…": "Серверы…",
    "No servers yet: press «Servers…» and add a subscription or links.":
        "Серверов пока нет: нажмите «Серверы…» и добавьте подписку или ссылки.",
    "Server: automatically, the fastest of {n}": "Сервер: автоматически, самый быстрый из {n}",
    "Server: automatically, the fastest in {country}": "Сервер: автоматически, самый быстрый ({country})",
    "Server: {name}": "Сервер: {name}",
    "Server: —": "Сервер: —",
    "Profiles decide, everything else goes {where}.": "Решают профили, всё остальное идёт {where}.",
    "No VPN server chosen: open «Servers…» and add some.": "VPN-сервер не выбран: откройте «Серверы…» и добавьте серверы.",
    "no servers in the answer": "в ответе нет серверов",
    "the service answered 404: the link is wrong or works only in its own app":
        "сервис ответил 404: ссылка неверна или работает только в его собственном приложении",
    "the service answered {code}": "сервис ответил {code}",
    # VPN source, clearer
    "Your VPN client": "ваш VPN-клиент",
    "Server from a subscription": "сервер из подписки",
    "Add a subscription or server links…": "Добавить подписку или ссылки серверов…",
    "The fastest of {n} servers": "Самый быстрый из {n} серверов",
    "The fastest in {country}": "Самый быстрый: {country}",
    "Choose a server…": "Выбрать сервер…",
    "Adapter: {name}": "Адаптер: {name}",
    "No VPN client adapter found — turn your VPN client on.": "Адаптер VPN-клиента не найден — включите VPN-клиент.",
    "Choose a VPN server": "Выбор VPN-сервера",
    "VPN goes through": "VPN идёт через",
    # ping, clearer
    "Ping": "Пинг",
    "Check ping": "Проверить пинг",
    "A real request through every shown server: the ping is the time it takes, the real exit is where traffic "
    "comes out. Not a knock on the port.":
        "Настоящий запрос через каждый показанный сервер: пинг — сколько он занял, реальный выход — где трафик "
        "выходит в интернет. Не просто стук в порт.",
    "the fastest in {country}": "самый быстрый ({country})",
    "the fastest of {n}": "самый быстрый из {n}",
    "Automatically: {where}": "Автоматически: {where}",
    "ping not checked yet": "пинг ещё не проверен",
    "built-in client": "встроенный клиент",
    # access for friends
    "Sharing": "Общий доступ",
    "Share…": "Поделиться…",
    "Share your server: personal links, traffic, limits":
        "Поделиться вашим сервером: личные ссылки, трафик, ограничения",
    "Status": "Состояние",
    "Traffic": "Трафик",
    "Limit": "Лимит",
    "Valid until": "Действует до",
    "Online": "В сети",
    "Port": "Порт",
    "now": "сейчас",
    "New person": "Новый пользователь",
    "no limit": "без ограничений",
    "days": "дн.",
    "GB": "ГБ",
    "MB": "МБ",
    "KB": "КБ",
    "B": "Б",
    "Valid for": "Срок",
    "Traffic limit": "Лимит трафика",
    "Create the link": "Создать ссылку",
    "Link for {name}": "Ссылка для {name}",
    "Send this link to {name}. It works in XmelTunnel («Choose a VPN server» → Add), Happ, v2rayN and other "
    "clients. Anyone with the link can use it: send it privately.":
        "Отправьте эту ссылку {name}. Она работает в XmelTunnel («Выбор VPN-сервера» → «Добавить»), Happ, v2rayN "
        "и других клиентах. Пользоваться ею может любой, у кого она есть: отправляйте лично.",
    "Copy": "Скопировать",
    "Copied": "Скопировано",
    "Each person gets a personal link: their own key and port on your server, no SSH or root. Guests cannot "
    "reach the server itself or local addresses, and mail ports are closed. Their traffic leaves from your "
    "server's IP: complaints about it would come to you.":
        "Каждый человек получает личную ссылку: свой ключ и порт на вашем сервере, без SSH и root. Гостям закрыт "
        "доступ к самому серверу и локальным адресам, почтовые порты тоже закрыты. Их трафик выходит с IP вашего "
        "сервера: жалобы на него придут вам.",
    "Add a person…": "Добавить человека…",
    "Copy the link": "Скопировать ссылку",
    "Rename…": "Переименовать…",
    "Pause / resume": "Пауза / возобновить",
    "Refresh": "Обновить",
    "First install Shadowsocks: Settings → Server → «Install on the server».":
        "Сначала установите Shadowsocks: «Настройки» → «Сервер» → «Установить на сервер».",
    "Choose a person in the list first.": "Сначала выберите человека в списке.",
    "Asking the server…": "Спрашиваю сервер…",
    "Could not reach the server: {err}": "Не удалось связаться с сервером: {err}",
    "People: {n}, online now: {m}.": "Людей: {n}, сейчас в сети: {m}.",
    "Paused now (time or traffic ran out): {names}.": "Поставлены на паузу (кончился срок или трафик): {names}.",
    "Saving on the server…": "Сохраняю на сервере…",
    "The server did not accept the change: {err}": "Сервер не принял изменение: {err}",
    "paused: time is up": "пауза: срок истёк",
    "paused: traffic is used up": "пауза: трафик исчерпан",
    "paused": "пауза",
    "active": "активен",
    "online ({n})": "в сети ({n})",
    "seen {ago}": "был {ago}",
    "Adding {name}…": "Добавляю: {name}…",
    "Rename": "Переименовать",
    "New name": "Новое имя",
    "Remove {name}? Their link stops working at once.": "Удалить {name}? Ссылка сразу перестанет работать.",
    "No free ports left (100 people at most).": "Свободных портов не осталось (не больше 100 человек).",
    "Guest": "Гость",
    "Connect to these servers through my VPN client (when they are blocked where I am)":
        "Подключаться к этим серверам через мой VPN-клиент (если там, где я, они заблокированы)",
    "Person": "Имя",
    "{n} days": "{n} дн.",
    "For example, Pete": "Например, Петя",
    "not connected yet": "ещё не подключался",
    # quick start 2
    "VPN from a subscription": "VPN по подписке",
    "Paste a subscription link or server links (VLESS, VMess, Trojan, Shadowsocks, Hysteria2, TUIC). XmelTunnel "
    "checks every server for real and picks the fastest.":
        "Вставьте ссылку подписки или ссылки серверов (VLESS, VMess, Trojan, Shadowsocks, Hysteria2, TUIC). "
        "XmelTunnel честно проверит каждый сервер и выберет самый быстрый.",
    "Rules on top of your VPN": "Правила поверх вашего VPN",
    "Happ, v2rayN or another VPN client stays on. Profiles decide what goes through the VPN, what direct, and what "
    "through your server: games direct, YouTube through the VPN, and so on.":
        "Happ, v2rayN или другой VPN-клиент остаётся включённым, а профили решают, что идёт через VPN, что напрямую, "
        "а что через ваш сервер: игры напрямую, YouTube через VPN и так далее.",
    "Your own server": "Свой сервер",
    "Chosen sites and apps (Claude, ChatGPT…) go through your Linux server over SSH. From there you can also share "
    "it: friends get personal links.":
        "Выбранные сайты и приложения (Claude, ChatGPT…) идут через ваш Linux-сервер по SSH. Им можно и поделиться: "
        "друзья получат личные ссылки.",
    "Pick where to start. All of it works together, and everything can be changed later.":
        "Выберите, с чего начать. Всё это работает вместе, а поменять можно потом.",
    "Connect through my VPN client": "Подключаться через мой VPN-клиент",
    "Turn on if these servers are blocked where you are: XmelTunnel will reach them through Happ, v2rayN or another "
    "VPN client that is running.":
        "Включите, если эти серверы у вас заблокированы: XmelTunnel будет подключаться к ним через запущенный "
        "Happ, v2rayN или другой VPN-клиент.",
    # VPN connect, server by a link
    "VPN": "VPN",
    "Paths": "Пути",
    "Shown while the VPN is connected.": "Видны, пока VPN подключён.",
    "VPN is connected": "VPN подключён",
    "Connected, but not every path answers": "Подключён, но не все пути отвечают",
    "Connecting…": "Подключаю…",
    "The VPN did not connect": "VPN не подключился",
    "VPN is disconnected": "VPN отключён",
    "Connect to route the whole PC by the profiles. While disconnected, only the sites of «through your server» "
    "profiles go through your server.":
        "Подключите, и весь ПК пойдёт по профилям. Пока VPN отключён, через ваш сервер идут только сайты профилей "
        "«через ваш сервер».",
    "Connect": "Подключить",
    "Disconnect": "Отключить",
    "VPN connected": "VPN подключён",
    "Link proxy": "Прокси по ссылке",
    "My own server (SSH key)": "Свой сервер (SSH-ключ)",
    "By a link": "По ссылке",
    "Paste the link someone shared with you (or any ss://, vless://, trojan://… link). XmelTunnel then uses that "
    "server as «Your server»: for the sites of «through your server» profiles, Claude Code and the VPN's «server» "
    "path. No SSH and no admin rights needed.":
        "Вставьте ссылку, которой с вами поделились (или любую ss://, vless://, trojan://…). XmelTunnel будет "
        "использовать этот сервер как «Ваш сервер»: для сайтов профилей «через ваш сервер», Claude Code и пути "
        "«Сервер» в VPN. Без SSH и без прав администратора.",
    "{proto} server {host}:{port} · «{name}»": "Сервер {proto} {host}:{port} · «{name}»",
    "Not a server link: {err}": "Это не ссылка на сервер: {err}",
    "Connection": "Подключение",
    "Send this link to {name}. In XmelTunnel it goes to Settings → Server → «By a link» (your server for their "
    "sites and apps) or to «Choose a VPN server» → Add (a VPN server); it also works in Happ and v2rayN. Anyone with "
    "the link can use it: send it privately.":
        "Отправьте эту ссылку {name}. В XmelTunnel её можно вставить в «Настройки» → «Сервер» → «По ссылке» (сервер для "
        "сайтов и программ из профилей) или в «Выбор VPN-сервера» → «Добавить» (как VPN-сервер). Работает и в Happ, "
        "v2rayN. Пользоваться ею может любой, у кого она есть: отправляйте лично.",
    # pages and server connect
    "Updates": "Обновления",
    "Server is disconnected": "Сервер отключён",
    "Waiting for the VPN": "Ждёт VPN",
    "The server waits for the VPN: it is reachable only through it.":
        "Сервер ждёт VPN: до него можно достучаться только через VPN.",
    "Sites of «through your server» profiles go direct until you connect it again.":
        "Сайты профилей «через ваш сервер» идут напрямую, пока вы его снова не подключите.",
    "Check the connection": "Проверить связь",
    "Checks right now that sites go out through your server: asks Cloudflare which IP and country it sees, and how "
    "long that takes.":
        "Сразу проверяет, что сайты выходят через ваш сервер: спрашивает у Cloudflare, какой IP и страну он видит, "
        "и сколько это занимает.",
    "Undo changes": "Отменить изменения",
    "Saved.": "Сохранено.",
    "What XmelTunnel did and what went wrong: useful when something does not work.":
        "Что делал XmelTunnel и что пошло не так: пригодится, если что-то не работает.",
    "Open the file": "Открыть файл",
    "Open the folder": "Открыть папку",
    "The log is empty.": "Журнал пуст.",
    "XmelTunnel updates itself from its GitHub releases; every file is checked by its checksum before it is installed.":
        "XmelTunnel обновляется сам из релизов на GitHub; каждый файл перед установкой сверяется по контрольной сумме.",
    "installed version": "установленная версия",
    "portable version": "портативная версия",
    "running from source": "запущен из исходников",
    "Running from source: update with git.": "Запущен из исходников: обновляйте через git.",
    "Version {v} is available.": "Доступна версия {v}.",
    "This is the latest version.": "Это последняя версия.",
    "Not checked yet.": "Ещё не проверялось.",
    # batch 7
    "disconnected by you": "отключён вами",
    "waits for the VPN": "ждёт VPN",
    "off while the server is disconnected": "выключен, пока сервер отключён",
    "Profiles are applied": "Профили применяются",
    "Your VPN client is on": "Ваш VPN-клиент включён",
    "Your VPN client is off": "Ваш VPN-клиент выключен",
    "XmelTunnel does not touch its traffic now. Apply the profiles to send games direct, chosen sites through your "
    "server and so on, on top of that client.":
        "XmelTunnel сейчас не трогает его трафик. Примените профили, чтобы поверх этого клиента игры шли напрямую, "
        "выбранные сайты — через ваш сервер и так далее.",
    "Apply profiles": "Применить профили",
    "Stop applying profiles": "Перестать применять",
    "Empty profile": "Пустой профиль",
    "Check the ping by itself when this window opens": "Проверять пинг сам при открытии этого окна",
    "Reach subscription servers through another VPN client": "Подключаться к серверам подписки через другой VPN-клиент",
    "Only if the subscription's servers are blocked where you are: XmelTunnel then connects to them through Happ, "
    "Throne or another VPN client that is running.":
        "Только если серверы подписки у вас заблокированы: тогда XmelTunnel подключается к ним через запущенный Happ, "
        "Throne или другой VPN-клиент.",
    "Traffic through this server while XmelTunnel's VPN used it: ↓ received, ↑ sent.":
        "Трафик через этот сервер, пока его использовал VPN XmelTunnel: ↓ получено, ↑ отправлено.",
    "Latency measured by sing-box. Click to sort.":
        "Задержка по встроенной проверке sing-box — как в Throne и других клиентах на sing-box. Нажмите, чтобы отсортировать.",
    "Click to connect": "Нажмите, чтобы подключить",
    "Click to disconnect": "Нажмите, чтобы отключить",
    "Click to apply profiles": "Нажмите, чтобы применить профили",
    "Click to stop applying profiles": "Нажмите, чтобы перестать применять профили",
    "Click to set up": "Нажмите, чтобы настроить",
    "Disconnecting…": "Отключается…",
    "What's new": "Что нового",
    "What changed in each version": "Что менялось в каждой версии",
    "Version {v}": "Версия {v}",
    "All versions": "Все версии",
    "Got it": "Понятно",
    "Updates since version {v}: {n}": "Обновлений с версии {v}: {n}",
    "Updated to {v}": "Обновились до {v}",
    "skipped: {n}": "пропущено: {n}",
    "Skipped servers:": "Пропущенные серверы:",
    "{scheme}:// links are not supported": "ссылки {scheme}:// не поддерживаются",
    "transport {name} is not supported": "транспорт {name} не поддерживается",
    '+ List…': '+ Список…',
    'Ad and tracking domains (v2fly category-ads-all).': 'Рекламные и следящие домены (v2fly category-ads-all).',
    'AdGuard also drops ads and trackers by itself. For finer control use a profile with the «Ads and trackers» list and «Block».': 'AdGuard и сам отсекает рекламу и трекеры. Чтобы управлять этим точнее, сделайте профиль со списком «Реклама и трекеры» и целью «Заблокировать».',
    'Add at least one site, program, folder or list.': 'Добавьте хотя бы один сайт, программу, папку или список.',
    'Add to a profile…': 'Добавить в профиль…',
    'Added {line} to «{name}». Open connections keep their way until they reconnect.': '{line} добавлено в «{name}». Уже открытые подключения идут прежним путём, пока не переподключатся.',
    'Address {ip}': 'Адрес {ip}',
    'Ads and trackers': 'Реклама и трекеры',
    'All paths': 'Все пути',
    'Asked on the far side of the tunnel, so the answer fits the country you exit in.': 'Спрашивается на той стороне туннеля, поэтому ответ подходит стране, из которой вы выходите.',
    'Blocked in Russia': 'Заблокированное в России',
    'Blocked in Russia (list)': 'Заблокированное в России (список)',
    'Close connection': 'Закрыть подключение',
    'Connections': 'Подключения',
    'Connections…': 'Подключения…',
    'DNS': 'DNS',
    'DNS for direct: an address like https://dns.example.com/dns-query.': 'DNS для «напрямую»: адрес вида https://dns.example.com/dns-query.',
    'DNS through the VPN: an IP address like 1.2.3.4.': 'DNS через VPN: IP-адрес вида 1.2.3.4.',
    'For sites that go direct. If this server is slow or cut where you are, everything direct is slow.': 'Для сайтов, которые идут напрямую. Если этот сервер у вас медленный или режется, тормозит всё прямое.',
    'If the chosen server does not answer, take another one by itself': 'Если выбранный сервер не отвечает, брать другой автоматически',
    'Live connections of the VPN: which program and site go which way. Select one and add it to a profile if it goes the wrong way.': 'Подключения VPN в реальном времени: какая программа и какой сайт идут каким путём. Если что-то идёт не туда, выберите строку и добавьте её в профиль.',
    "Microsoft's telemetry servers.": 'Серверы телеметрии Microsoft.',
    'New profile…': 'Новый профиль…',
    'One entry per line: a site (subdomains included), a program (name.exe), a folder (every program inside it), an IP/subnet or a ready-made list (list:…). # starts a comment.': 'По одной записи в строке: сайт (с поддоменами), программа (name.exe), папка (все программы внутри), IP/подсеть или готовый список (list:…). # — комментарий.',
    'Only {site}': 'Только {site}',
    'Open only from Russia': 'Открывается только из России',
    'Program {name} (all its traffic)': 'Программа {name} (весь её трафик)',
    'Refused: the sites do not open, the programs get no internet. Works while the VPN is connected.': 'Блокируется: сайты не открываются, программы остаются без интернета. Работает, пока VPN подключён.',
    'Russian services that refuse foreign addresses: banks, Gosuslugi and others.': 'Российские сервисы, которые не пускают с зарубежных адресов: банки, Госуслуги и другие.',
    'Russian sites': 'Российские сайты',
    'Russian sites (list)': 'Российские сайты (список)',
    'Search by program or site': 'Поиск по программе или сайту',
    'Site {site} (with subdomains)': 'Сайт {site} (с поддоменами)',
    'Sites and addresses blocked or slowed down in Russia, updated every day.': 'Сайты и адреса, заблокированные или замедленные в России. Обновляется каждый день.',
    'Sites go through your server always; programs, folders, subnets and lists — while the VPN is connected.': 'Сайты идут через ваш сервер всегда, программы, папки, подсети и списки — пока VPN подключён.',
    'Sites in .ru, .рф and other Russian zones and Russian IP addresses.': 'Сайты в .ru, .рф и других российских зонах и российские IP-адреса.',
    'The VPN is not connected: nothing to show.': 'VPN не подключён: показывать нечего.',
    'The chosen server did not answer at the last connect: {name} is used instead.': 'При последнем подключении выбранный сервер не ответил, вместо него используется {name}.',
    'The program opens it again, by the current profiles.': 'Программа откроет его заново — уже по текущим профилям.',
    'The rule of sing-box that chose the path.': 'Правило sing-box, которое выбрало путь.',
    'Through the VPN and your server': 'Через VPN и ваш сервер',
    'What goes where right now: every program and site with its path and traffic.': 'Что куда идёт прямо сейчас: каждая программа и сайт, их путь и трафик.',
    'Which servers turn site names into addresses while the VPN is connected. Direct names go by DNS over HTTPS: providers cannot see or change them, and VPN clients do not block it.': 'Какие серверы превращают имена сайтов в адреса, пока VPN подключён. Имена для «напрямую» идут по DNS over HTTPS: провайдер их не видит и не подменяет, а VPN-клиенты такой DNS не блокируют.',
    'Windows telemetry': 'Телеметрия Windows',
    'Your own…': 'Свой…',
    'lists: {n}': 'списков: {n}',
    'off': 'выкл.',
    '{line} is already in «{name}».': '{line} уже есть в «{name}».',
    '{n} connections · ↓ {down}/s ↑ {up}/s': 'Подключений: {n} · ↓ {down}/с ↑ {up}/с',
    'Block': 'Заблокировать',
    'Blocked': 'Блок',
    'Program': 'Программа',
    'Site or address': 'Сайт или адрес',
    'Path': 'Путь',
    'Rule': 'Правило',
    'Speed': 'Скорость',
    'Received': 'Получено',
    'Sent': 'Отправлено',
    'Program / where to': 'Программа / куда',
    'Why': 'Почему',
    "XmelTunnel's own check": 'Проверка XmelTunnel',
    'Local network': 'Локальная сеть',
    's': 'с',
    'What goes where right now, program by program. If something goes the wrong way, select it and add it to a profile.': 'Что куда идёт прямо сейчас — по программам. Если что-то идёт не туда, выберите строку и добавьте её в профиль.',
    'Expand all': 'Развернуть всё',
    'Collapse all': 'Свернуть всё',
    'The profile or list that sent it this way.': 'Профиль или список, который отправил подключение этим путём.',
    '↓ received, ↑ sent while the connection is open.': '↓ получено, ↑ отправлено, пока подключение открыто.',
    'System and unknown': 'Система и неизвестные',
    'sing-box could not tell which program this is (often Windows itself).': 'sing-box не смог определить программу (часто это сама Windows).',
    '{n} reasons': 'причин: {n}',
    'Programs: {p} · connections: {n} · ↓ {down}/s ↑ {up}/s': 'Программ: {p} · подключений: {n} · ↓ {down}/с ↑ {up}/с',
    'Close all of the program': 'Закрыть все подключения программы',
}
