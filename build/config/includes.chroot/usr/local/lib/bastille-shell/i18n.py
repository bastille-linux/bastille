"""Bastille shell translations and the system-language helpers.

English strings are the keys: t("Restart") returns the string for the active language, or the
English text when there is no translation. The active language is, in order:
  1. $BASTILLE_LANG (set by the login screen for this session)
  2. ~/.config/bastille/locale.conf   (written by Settings → Language & Region)
  3. $LANG / $LC_ALL
"""

import os
import re

CONF = os.path.expanduser("~/.config/bastille/locale.conf")

# code, native name, English name, glibc locale
LANGUAGES = [
    ("en", "English", "English", "en_US.UTF-8"),
    ("de", "Deutsch", "German", "de_DE.UTF-8"),
    ("fr", "Français", "French", "fr_FR.UTF-8"),
    ("es", "Español", "Spanish", "es_ES.UTF-8"),
    ("it", "Italiano", "Italian", "it_IT.UTF-8"),
    ("pt", "Português", "Portuguese", "pt_PT.UTF-8"),
    ("pl", "Polski", "Polish", "pl_PL.UTF-8"),
    ("lt", "Lietuvių", "Lithuanian", "lt_LT.UTF-8"),
    ("ru", "Русский", "Russian", "ru_RU.UTF-8"),
    ("uk", "Українська", "Ukrainian", "uk_UA.UTF-8"),
    ("zh", "简体中文", "Chinese (Simplified)", "zh_CN.UTF-8"),
    ("ja", "日本語", "Japanese", "ja_JP.UTF-8"),
    ("ko", "한국어", "Korean", "ko_KR.UTF-8"),
]
BY_CODE = {c: (n, e, loc) for c, n, e, loc in LANGUAGES}

T = {
    "de": {
        "Search": "Suche", "Applications": "Programme", "Files": "Dateien", "Clipboard": "Zwischenablage", "Actions": "Aktionen",
        "Search apps, files and actions…": "Programme, Dateien und Aktionen durchsuchen…", "Search applications": "Programme durchsuchen",
        "Search files": "Dateien durchsuchen", "Search clipboard": "Zwischenablage durchsuchen", "Home": "Persönlicher Ordner",
        "Clipboard history is empty": "Die Zwischenablage ist leer", "App": "Programm", "File": "Datei", "Action": "Aktion",
        "Navigate": "Navigieren", "Open": "Öffnen", "Close": "Schließen", "Lock Screen": "Bildschirm sperren",
        "Do Not Disturb": "Nicht stören", "Control Center": "Kontrollzentrum", "Settings": "Einstellungen", "App Store": "App Store",
        "Force Quit…": "Sofort beenden…", "Log Out": "Abmelden", "Restart": "Neu starten", "Power Off": "Ausschalten",
        "Available in Bastille Apps": "In Bastille Apps verfügbar", "Application": "Programm", "Get in Store": "Im Store laden",
        "Password or PIN": "Passwort oder PIN", "Sign in": "Anmelden", "Signing in…": "Anmeldung läuft…",
        "Incorrect password or PIN.": "Falsches Passwort oder falsche PIN.", "Language": "Sprache", "Lock": "Sperren",
        "Suspend": "Ruhezustand", "Power off": "Ausschalten", "Restart now?": "Jetzt neu starten?",
        "Open apps will be closed and anything unsaved will be lost.": "Geöffnete Programme werden geschlossen, nicht gespeicherte Daten gehen verloren.",
        "Cancel": "Abbrechen", "Shut down now?": "Jetzt ausschalten?", "Shut Down": "Ausschalten", "Sleep": "Ruhezustand",
        "About This Bastille": "Über dieses Bastille", "System Settings…": "Systemeinstellungen…", "App Store…": "App Store…",
        "Recent Items": "Zuletzt benutzt", "No recent items": "Keine zuletzt benutzten Objekte", "Shut Down…": "Ausschalten…", "Restart…": "Neu starten…",
        "Log Out…": "Abmelden…", "Network settings": "Netzwerkeinstellungen",
    },
    "fr": {
        "Search": "Recherche", "Applications": "Applications", "Files": "Fichiers", "Clipboard": "Presse-papiers", "Actions": "Actions",
        "Search apps, files and actions…": "Rechercher apps, fichiers et actions…", "Search applications": "Rechercher des applications",
        "Search files": "Rechercher des fichiers", "Search clipboard": "Rechercher dans le presse-papiers", "Home": "Dossier personnel",
        "Clipboard history is empty": "Le presse-papiers est vide", "App": "App", "File": "Fichier", "Action": "Action",
        "Navigate": "Naviguer", "Open": "Ouvrir", "Close": "Fermer", "Lock Screen": "Verrouiller l’écran",
        "Do Not Disturb": "Ne pas déranger", "Control Center": "Centre de contrôle", "Settings": "Réglages", "App Store": "App Store",
        "Force Quit…": "Forcer à quitter…", "Log Out": "Se déconnecter", "Restart": "Redémarrer", "Power Off": "Éteindre",
        "Available in Bastille Apps": "Disponible dans Bastille Apps", "Application": "Application", "Get in Store": "Obtenir dans le Store",
        "Password or PIN": "Mot de passe ou code PIN", "Sign in": "Se connecter", "Signing in…": "Connexion…",
        "Incorrect password or PIN.": "Mot de passe ou code PIN incorrect.", "Language": "Langue", "Lock": "Verrouiller",
        "Suspend": "Mettre en veille", "Power off": "Éteindre", "Restart now?": "Redémarrer maintenant ?",
        "Open apps will be closed and anything unsaved will be lost.": "Les apps ouvertes seront fermées et les données non enregistrées seront perdues.",
        "Cancel": "Annuler", "Shut down now?": "Éteindre maintenant ?", "Shut Down": "Éteindre", "Sleep": "Mise en veille",
        "About This Bastille": "À propos de ce Bastille", "System Settings…": "Réglages Système…", "App Store…": "App Store…",
        "Recent Items": "Éléments récents", "No recent items": "Aucun élément récent", "Shut Down…": "Éteindre…", "Restart…": "Redémarrer…",
        "Log Out…": "Se déconnecter…", "Network settings": "Réglages réseau",
    },
    "es": {
        "Search": "Buscar", "Applications": "Aplicaciones", "Files": "Archivos", "Clipboard": "Portapapeles", "Actions": "Acciones",
        "Search apps, files and actions…": "Buscar apps, archivos y acciones…", "Search applications": "Buscar aplicaciones",
        "Search files": "Buscar archivos", "Search clipboard": "Buscar en el portapapeles", "Home": "Carpeta personal",
        "Clipboard history is empty": "El portapapeles está vacío", "App": "App", "File": "Archivo", "Action": "Acción",
        "Navigate": "Navegar", "Open": "Abrir", "Close": "Cerrar", "Lock Screen": "Bloquear pantalla",
        "Do Not Disturb": "No molestar", "Control Center": "Centro de control", "Settings": "Ajustes", "App Store": "App Store",
        "Force Quit…": "Forzar salida…", "Log Out": "Cerrar sesión", "Restart": "Reiniciar", "Power Off": "Apagar",
        "Available in Bastille Apps": "Disponible en Bastille Apps", "Application": "Aplicación", "Get in Store": "Obtener en la tienda",
        "Password or PIN": "Contraseña o PIN", "Sign in": "Iniciar sesión", "Signing in…": "Iniciando sesión…",
        "Incorrect password or PIN.": "Contraseña o PIN incorrectos.", "Language": "Idioma", "Lock": "Bloquear",
        "Suspend": "Suspender", "Power off": "Apagar", "Restart now?": "¿Reiniciar ahora?",
        "Open apps will be closed and anything unsaved will be lost.": "Las apps abiertas se cerrarán y se perderá lo que no esté guardado.",
        "Cancel": "Cancelar", "Shut down now?": "¿Apagar ahora?", "Shut Down": "Apagar", "Sleep": "Suspender",
        "About This Bastille": "Acerca de este Bastille", "System Settings…": "Ajustes del sistema…", "App Store…": "App Store…",
        "Recent Items": "Elementos recientes", "No recent items": "Sin elementos recientes", "Shut Down…": "Apagar…", "Restart…": "Reiniciar…",
        "Log Out…": "Cerrar sesión…", "Network settings": "Ajustes de red",
    },
    "it": {
        "Search": "Cerca", "Applications": "Applicazioni", "Files": "File", "Clipboard": "Appunti", "Actions": "Azioni",
        "Search apps, files and actions…": "Cerca app, file e azioni…", "Search applications": "Cerca applicazioni",
        "Search files": "Cerca file", "Search clipboard": "Cerca negli appunti", "Home": "Cartella personale",
        "Clipboard history is empty": "Gli appunti sono vuoti", "App": "App", "File": "File", "Action": "Azione",
        "Navigate": "Naviga", "Open": "Apri", "Close": "Chiudi", "Lock Screen": "Blocca schermo",
        "Do Not Disturb": "Non disturbare", "Control Center": "Centro di controllo", "Settings": "Impostazioni", "App Store": "App Store",
        "Force Quit…": "Uscita forzata…", "Log Out": "Esci", "Restart": "Riavvia", "Power Off": "Spegni",
        "Available in Bastille Apps": "Disponibile in Bastille Apps", "Application": "Applicazione", "Get in Store": "Ottieni dallo Store",
        "Password or PIN": "Password o PIN", "Sign in": "Accedi", "Signing in…": "Accesso in corso…",
        "Incorrect password or PIN.": "Password o PIN errati.", "Language": "Lingua", "Lock": "Blocca",
        "Suspend": "Sospendi", "Power off": "Spegni", "Restart now?": "Riavviare ora?",
        "Open apps will be closed and anything unsaved will be lost.": "Le app aperte verranno chiuse e i dati non salvati andranno persi.",
        "Cancel": "Annulla", "Shut down now?": "Spegnere ora?", "Shut Down": "Spegni", "Sleep": "Stop",
        "About This Bastille": "Informazioni su questo Bastille", "System Settings…": "Impostazioni di Sistema…", "App Store…": "App Store…",
        "Recent Items": "Elementi recenti", "No recent items": "Nessun elemento recente", "Shut Down…": "Spegni…", "Restart…": "Riavvia…",
        "Log Out…": "Esci…", "Network settings": "Impostazioni di rete",
    },
    "pt": {
        "Search": "Pesquisar", "Applications": "Aplicações", "Files": "Ficheiros", "Clipboard": "Área de transferência", "Actions": "Ações",
        "Search apps, files and actions…": "Pesquisar apps, ficheiros e ações…", "Search applications": "Pesquisar aplicações",
        "Search files": "Pesquisar ficheiros", "Search clipboard": "Pesquisar na área de transferência", "Home": "Pasta pessoal",
        "Clipboard history is empty": "A área de transferência está vazia", "App": "App", "File": "Ficheiro", "Action": "Ação",
        "Navigate": "Navegar", "Open": "Abrir", "Close": "Fechar", "Lock Screen": "Bloquear ecrã",
        "Do Not Disturb": "Não incomodar", "Control Center": "Centro de controlo", "Settings": "Definições", "App Store": "App Store",
        "Force Quit…": "Forçar saída…", "Log Out": "Terminar sessão", "Restart": "Reiniciar", "Power Off": "Desligar",
        "Available in Bastille Apps": "Disponível em Bastille Apps", "Application": "Aplicação", "Get in Store": "Obter na loja",
        "Password or PIN": "Palavra-passe ou PIN", "Sign in": "Iniciar sessão", "Signing in…": "A iniciar sessão…",
        "Incorrect password or PIN.": "Palavra-passe ou PIN incorretos.", "Language": "Idioma", "Lock": "Bloquear",
        "Suspend": "Suspender", "Power off": "Desligar", "Restart now?": "Reiniciar agora?",
        "Open apps will be closed and anything unsaved will be lost.": "As apps abertas serão fechadas e o que não estiver guardado perder-se-á.",
        "Cancel": "Cancelar", "Shut down now?": "Desligar agora?", "Shut Down": "Desligar", "Sleep": "Suspender",
        "About This Bastille": "Acerca deste Bastille", "System Settings…": "Definições do sistema…", "App Store…": "App Store…",
        "Recent Items": "Itens recentes", "No recent items": "Sem itens recentes", "Shut Down…": "Desligar…", "Restart…": "Reiniciar…",
        "Log Out…": "Terminar sessão…", "Network settings": "Definições de rede",
    },
    "pl": {
        "Search": "Szukaj", "Applications": "Aplikacje", "Files": "Pliki", "Clipboard": "Schowek", "Actions": "Akcje",
        "Search apps, files and actions…": "Szukaj aplikacji, plików i akcji…", "Search applications": "Szukaj aplikacji",
        "Search files": "Szukaj plików", "Search clipboard": "Szukaj w schowku", "Home": "Katalog domowy",
        "Clipboard history is empty": "Schowek jest pusty", "App": "Aplikacja", "File": "Plik", "Action": "Akcja",
        "Navigate": "Nawigacja", "Open": "Otwórz", "Close": "Zamknij", "Lock Screen": "Zablokuj ekran",
        "Do Not Disturb": "Nie przeszkadzać", "Control Center": "Centrum sterowania", "Settings": "Ustawienia", "App Store": "App Store",
        "Force Quit…": "Wymuś zakończenie…", "Log Out": "Wyloguj", "Restart": "Uruchom ponownie", "Power Off": "Wyłącz",
        "Available in Bastille Apps": "Dostępne w Bastille Apps", "Application": "Aplikacja", "Get in Store": "Pobierz ze sklepu",
        "Password or PIN": "Hasło lub PIN", "Sign in": "Zaloguj się", "Signing in…": "Logowanie…",
        "Incorrect password or PIN.": "Nieprawidłowe hasło lub PIN.", "Language": "Język", "Lock": "Zablokuj",
        "Suspend": "Uśpij", "Power off": "Wyłącz", "Restart now?": "Uruchomić ponownie teraz?",
        "Open apps will be closed and anything unsaved will be lost.": "Otwarte aplikacje zostaną zamknięte, a niezapisane dane przepadną.",
        "Cancel": "Anuluj", "Shut down now?": "Wyłączyć teraz?", "Shut Down": "Wyłącz", "Sleep": "Uśpij",
        "About This Bastille": "O tym Bastille", "System Settings…": "Ustawienia systemowe…", "App Store…": "App Store…",
        "Recent Items": "Ostatnie", "No recent items": "Brak ostatnich elementów", "Shut Down…": "Wyłącz…", "Restart…": "Uruchom ponownie…",
        "Log Out…": "Wyloguj…", "Network settings": "Ustawienia sieci",
    },
    "lt": {
        "Search": "Paieška", "Applications": "Programos", "Files": "Failai", "Clipboard": "Iškarpinė", "Actions": "Veiksmai",
        "Search apps, files and actions…": "Ieškoti programų, failų ir veiksmų…", "Search applications": "Ieškoti programų",
        "Search files": "Ieškoti failų", "Search clipboard": "Ieškoti iškarpinėje", "Home": "Namų aplankas",
        "Clipboard history is empty": "Iškarpinė tuščia", "App": "Programa", "File": "Failas", "Action": "Veiksmas",
        "Navigate": "Naršyti", "Open": "Atidaryti", "Close": "Uždaryti", "Lock Screen": "Užrakinti ekraną",
        "Do Not Disturb": "Netrukdyti", "Control Center": "Valdymo centras", "Settings": "Nustatymai", "App Store": "Programų parduotuvė",
        "Force Quit…": "Priverstinai uždaryti…", "Log Out": "Atsijungti", "Restart": "Paleisti iš naujo", "Power Off": "Išjungti",
        "Available in Bastille Apps": "Prieinama „Bastille Apps“", "Application": "Programa", "Get in Store": "Gauti parduotuvėje",
        "Password or PIN": "Slaptažodis arba PIN", "Sign in": "Prisijungti", "Signing in…": "Prisijungiama…",
        "Incorrect password or PIN.": "Neteisingas slaptažodis arba PIN.", "Language": "Kalba", "Lock": "Užrakinti",
        "Suspend": "Užmigdyti", "Power off": "Išjungti", "Restart now?": "Paleisti iš naujo dabar?",
        "Open apps will be closed and anything unsaved will be lost.": "Atidarytos programos bus uždarytos, o neišsaugoti duomenys prarasti.",
        "Cancel": "Atšaukti", "Shut down now?": "Išjungti dabar?", "Shut Down": "Išjungti", "Sleep": "Užmigdyti",
        "About This Bastille": "Apie šį „Bastille“", "System Settings…": "Sistemos nustatymai…", "App Store…": "Programų parduotuvė…",
        "Recent Items": "Neseniai naudota", "No recent items": "Nėra neseniai naudotų elementų", "Shut Down…": "Išjungti…", "Restart…": "Paleisti iš naujo…",
        "Log Out…": "Atsijungti…", "Network settings": "Tinklo nustatymai",
    },
    "ru": {
        "Search": "Поиск", "Applications": "Приложения", "Files": "Файлы", "Clipboard": "Буфер обмена", "Actions": "Действия",
        "Search apps, files and actions…": "Поиск приложений, файлов и действий…", "Search applications": "Поиск приложений",
        "Search files": "Поиск файлов", "Search clipboard": "Поиск в буфере обмена", "Home": "Домашняя папка",
        "Clipboard history is empty": "Буфер обмена пуст", "App": "Приложение", "File": "Файл", "Action": "Действие",
        "Navigate": "Навигация", "Open": "Открыть", "Close": "Закрыть", "Lock Screen": "Заблокировать экран",
        "Do Not Disturb": "Не беспокоить", "Control Center": "Пункт управления", "Settings": "Настройки", "App Store": "App Store",
        "Force Quit…": "Завершить принудительно…", "Log Out": "Выйти", "Restart": "Перезагрузить", "Power Off": "Выключить",
        "Available in Bastille Apps": "Доступно в Bastille Apps", "Application": "Приложение", "Get in Store": "Получить в магазине",
        "Password or PIN": "Пароль или PIN-код", "Sign in": "Войти", "Signing in…": "Вход…",
        "Incorrect password or PIN.": "Неверный пароль или PIN-код.", "Language": "Язык", "Lock": "Заблокировать",
        "Suspend": "Спящий режим", "Power off": "Выключить", "Restart now?": "Перезагрузить сейчас?",
        "Open apps will be closed and anything unsaved will be lost.": "Открытые приложения будут закрыты, несохранённые данные будут потеряны.",
        "Cancel": "Отмена", "Shut down now?": "Выключить сейчас?", "Shut Down": "Выключить", "Sleep": "Сон",
        "About This Bastille": "Об этом Bastille", "System Settings…": "Системные настройки…", "App Store…": "App Store…",
        "Recent Items": "Недавние", "No recent items": "Нет недавних элементов", "Shut Down…": "Выключить…", "Restart…": "Перезагрузить…",
        "Log Out…": "Выйти…", "Network settings": "Настройки сети",
    },
    "uk": {
        "Search": "Пошук", "Applications": "Програми", "Files": "Файли", "Clipboard": "Буфер обміну", "Actions": "Дії",
        "Search apps, files and actions…": "Пошук програм, файлів і дій…", "Search applications": "Пошук програм",
        "Search files": "Пошук файлів", "Search clipboard": "Пошук у буфері обміну", "Home": "Домашня тека",
        "Clipboard history is empty": "Буфер обміну порожній", "App": "Програма", "File": "Файл", "Action": "Дія",
        "Navigate": "Навігація", "Open": "Відкрити", "Close": "Закрити", "Lock Screen": "Заблокувати екран",
        "Do Not Disturb": "Не турбувати", "Control Center": "Центр керування", "Settings": "Налаштування", "App Store": "App Store",
        "Force Quit…": "Примусово завершити…", "Log Out": "Вийти", "Restart": "Перезавантажити", "Power Off": "Вимкнути",
        "Available in Bastille Apps": "Доступно в Bastille Apps", "Application": "Програма", "Get in Store": "Отримати в магазині",
        "Password or PIN": "Пароль або PIN-код", "Sign in": "Увійти", "Signing in…": "Вхід…",
        "Incorrect password or PIN.": "Невірний пароль або PIN-код.", "Language": "Мова", "Lock": "Заблокувати",
        "Suspend": "Режим сну", "Power off": "Вимкнути", "Restart now?": "Перезавантажити зараз?",
        "Open apps will be closed and anything unsaved will be lost.": "Відкриті програми буде закрито, а незбережені дані буде втрачено.",
        "Cancel": "Скасувати", "Shut down now?": "Вимкнути зараз?", "Shut Down": "Вимкнути", "Sleep": "Сон",
        "About This Bastille": "Про цей Bastille", "System Settings…": "Системні налаштування…", "App Store…": "App Store…",
        "Recent Items": "Нещодавні", "No recent items": "Немає нещодавніх елементів", "Shut Down…": "Вимкнути…", "Restart…": "Перезавантажити…",
        "Log Out…": "Вийти…", "Network settings": "Налаштування мережі",
    },
    "zh": {
        "Search": "搜索", "Applications": "应用程序", "Files": "文件", "Clipboard": "剪贴板", "Actions": "操作",
        "Search apps, files and actions…": "搜索应用、文件和操作…", "Search applications": "搜索应用程序",
        "Search files": "搜索文件", "Search clipboard": "搜索剪贴板", "Home": "个人文件夹",
        "Clipboard history is empty": "剪贴板为空", "App": "应用", "File": "文件", "Action": "操作",
        "Navigate": "导航", "Open": "打开", "Close": "关闭", "Lock Screen": "锁定屏幕",
        "Do Not Disturb": "勿扰模式", "Control Center": "控制中心", "Settings": "设置", "App Store": "应用商店",
        "Force Quit…": "强制退出…", "Log Out": "退出登录", "Restart": "重新启动", "Power Off": "关机",
        "Available in Bastille Apps": "可在 Bastille 应用中获取", "Application": "应用程序", "Get in Store": "前往商店获取",
        "Password or PIN": "密码或 PIN", "Sign in": "登录", "Signing in…": "正在登录…",
        "Incorrect password or PIN.": "密码或 PIN 不正确。", "Language": "语言", "Lock": "锁定",
        "Suspend": "睡眠", "Power off": "关机", "Restart now?": "现在重新启动？",
        "Open apps will be closed and anything unsaved will be lost.": "打开的应用将被关闭，未保存的内容将会丢失。",
        "Cancel": "取消", "Shut down now?": "现在关机？", "Shut Down": "关机", "Sleep": "睡眠",
        "About This Bastille": "关于本 Bastille", "System Settings…": "系统设置…", "App Store…": "应用商店…",
        "Recent Items": "最近项目", "No recent items": "没有最近项目", "Shut Down…": "关机…", "Restart…": "重新启动…",
        "Log Out…": "退出登录…", "Network settings": "网络设置",
    },
    "ja": {
        "Search": "検索", "Applications": "アプリケーション", "Files": "ファイル", "Clipboard": "クリップボード", "Actions": "アクション",
        "Search apps, files and actions…": "アプリ、ファイル、アクションを検索…", "Search applications": "アプリケーションを検索",
        "Search files": "ファイルを検索", "Search clipboard": "クリップボードを検索", "Home": "ホーム",
        "Clipboard history is empty": "クリップボードは空です", "App": "アプリ", "File": "ファイル", "Action": "アクション",
        "Navigate": "移動", "Open": "開く", "Close": "閉じる", "Lock Screen": "画面をロック",
        "Do Not Disturb": "おやすみモード", "Control Center": "コントロールセンター", "Settings": "設定", "App Store": "App Store",
        "Force Quit…": "強制終了…", "Log Out": "ログアウト", "Restart": "再起動", "Power Off": "シャットダウン",
        "Available in Bastille Apps": "Bastille Apps で入手できます", "Application": "アプリケーション", "Get in Store": "ストアで入手",
        "Password or PIN": "パスワードまたはPIN", "Sign in": "サインイン", "Signing in…": "サインイン中…",
        "Incorrect password or PIN.": "パスワードまたはPINが正しくありません。", "Language": "言語", "Lock": "ロック",
        "Suspend": "スリープ", "Power off": "シャットダウン", "Restart now?": "今すぐ再起動しますか？",
        "Open apps will be closed and anything unsaved will be lost.": "開いているアプリは閉じられ、保存されていない内容は失われます。",
        "Cancel": "キャンセル", "Shut down now?": "今すぐシャットダウンしますか？", "Shut Down": "シャットダウン", "Sleep": "スリープ",
        "About This Bastille": "この Bastille について", "System Settings…": "システム設定…", "App Store…": "App Store…",
        "Recent Items": "最近使った項目", "No recent items": "最近使った項目はありません", "Shut Down…": "シャットダウン…", "Restart…": "再起動…",
        "Log Out…": "ログアウト…", "Network settings": "ネットワーク設定",
    },
    "ko": {
        "Search": "검색", "Applications": "응용 프로그램", "Files": "파일", "Clipboard": "클립보드", "Actions": "동작",
        "Search apps, files and actions…": "앱, 파일, 동작 검색…", "Search applications": "응용 프로그램 검색",
        "Search files": "파일 검색", "Search clipboard": "클립보드 검색", "Home": "홈",
        "Clipboard history is empty": "클립보드가 비어 있습니다", "App": "앱", "File": "파일", "Action": "동작",
        "Navigate": "이동", "Open": "열기", "Close": "닫기", "Lock Screen": "화면 잠금",
        "Do Not Disturb": "방해 금지", "Control Center": "제어 센터", "Settings": "설정", "App Store": "앱 스토어",
        "Force Quit…": "강제 종료…", "Log Out": "로그아웃", "Restart": "재시동", "Power Off": "시스템 종료",
        "Available in Bastille Apps": "Bastille Apps에서 받을 수 있습니다", "Application": "응용 프로그램", "Get in Store": "스토어에서 받기",
        "Password or PIN": "암호 또는 PIN", "Sign in": "로그인", "Signing in…": "로그인하는 중…",
        "Incorrect password or PIN.": "암호 또는 PIN이 올바르지 않습니다.", "Language": "언어", "Lock": "잠금",
        "Suspend": "잠자기", "Power off": "시스템 종료", "Restart now?": "지금 재시동하시겠습니까?",
        "Open apps will be closed and anything unsaved will be lost.": "열려 있는 앱이 닫히고 저장하지 않은 내용은 사라집니다.",
        "Cancel": "취소", "Shut down now?": "지금 시스템을 종료하시겠습니까?", "Shut Down": "시스템 종료", "Sleep": "잠자기",
        "About This Bastille": "이 Bastille에 관하여", "System Settings…": "시스템 설정…", "App Store…": "앱 스토어…",
        "Recent Items": "최근 항목", "No recent items": "최근 항목 없음", "Shut Down…": "시스템 종료…", "Restart…": "재시동…",
        "Log Out…": "로그아웃…", "Network settings": "네트워크 설정",
    },
}


def _read_conf():
    try:
        with open(CONF) as f:
            for line in f:
                m = re.match(r"\s*LANGUAGE\s*=\s*([A-Za-z_]+)", line)
                if m:
                    return m.group(1)[:2].lower() if not m.group(1).lower().startswith("zh") else "zh"
    except OSError:
        pass
    return None


def current():
    """Active UI language code (falls back to English)."""
    code = os.environ.get("BASTILLE_LANG") or _read_conf()
    if not code:
        env = os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
        code = "zh" if env.lower().startswith("zh") else env[:2].lower()
    return code if code in BY_CODE else "en"


def t(text):
    """Translate an English UI string."""
    return T.get(current(), {}).get(text, text)


def locale_for(code):
    return BY_CODE.get(code, BY_CODE["en"])[2]


def save(code):
    """Persist the language for this user; the session script exports LANG from it at login."""
    loc = locale_for(code)
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    with open(CONF, "w") as f:
        f.write(f"LANGUAGE={code}\nLANG={loc}\nLC_ALL={loc}\n")
    return loc


def apply_to_process():
    """Make strftime/gettext in this process follow the user's language (call once at start-up)."""
    import locale
    code = current()
    loc = locale_for(code)
    os.environ["LANG"] = loc
    for cat in (locale.LC_TIME, locale.LC_COLLATE):
        for cand in (loc, loc.replace("UTF-8", "utf8"), "C.UTF-8"):
            try:
                locale.setlocale(cat, cand)
                break
            except locale.Error:
                continue


if __name__ == "__main__":     # python3 i18n.py locale de  →  de_DE.UTF-8   (used by bastille-session)
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "locale":
        print(locale_for(sys.argv[2]))
    elif len(sys.argv) == 2 and sys.argv[1] == "current":
        print(current())
