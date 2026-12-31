"""Язык программы. Русский текст стоит прямо в коде и служит ключом, английский и немецкий лежат здесь.

Слова окна на этих трёх языках в window/words.js, просьбы в чат в prompts_ru.py, prompts_en.py и prompts_de.py. Остальные языки
целиком в папке translations: в файле window это слова окна, messages эти же фразы. Новый язык: такой же файл, строка в LANGUAGES
и ENGLISH и словарь в glossary.py, чтобы программа понимала на нём просьбы.
"""
import ctypes
import json
from pathlib import Path

LANGUAGES = {'ru': 'Русский', 'en': 'English', 'de': 'Deutsch', 'es': 'Español', 'fr': 'Français', 'id': 'Bahasa Indonesia', 'pl': 'Polski', 'pt-BR': 'Português (Brasil)',
             'vi': 'Tiếng Việt', 'tr': 'Türkçe', 'cs': 'Čeština', 'ja': '日本語', 'ko': '한국어', 'zh-CN': '简体中文', 'zh-TW': '繁體中文'}
ENGLISH = {'es': 'Spanish', 'fr': 'French', 'id': 'Indonesian', 'pl': 'Polish', 'pt-BR': 'Brazilian Portuguese', 'vi': 'Vietnamese', 'tr': 'Turkish', 'cs': 'Czech',
           'ja': 'Japanese', 'ko': 'Korean', 'zh-CN': 'Simplified Chinese', 'zh-TW': 'Traditional Chinese'}      # языки из папки translations
WINDOWS = {0x19: 'ru', 0x07: 'de', 0x0A: 'es', 0x0C: 'fr', 0x21: 'id', 0x15: 'pl', 0x16: 'pt-BR', 0x2A: 'vi', 0x1F: 'tr', 0x05: 'cs', 0x11: 'ja', 0x12: 'ko', 0x04: 'zh-CN'}
TRADITIONAL = (0x0404, 0x0C04, 0x1404, 0x7C04)         # Тайвань, Гонконг и Макао пишут по-китайски традиционно
now = 'ru'

EN = {
    # окно не открылось
    'Для окна нужен Microsoft Edge WebView2, а на этом компьютере его нет. Он бесплатный.\n\n'
    'Открыть страницу Microsoft, где его скачать?':
        'The window needs Microsoft Edge WebView2, and this computer does not have it. It is free.\n\n'
        'Open the Microsoft page where you can download it?',
    'Animated Wall не смогла открыть своё окно. Перезагрузи компьютер и попробуй ещё раз.\n\n':
        'Animated Wall could not open its window. Restart the computer and try again.\n\n',
    'Портативная версия не может сохранять файлы в папке:\n{}\n\n'
    'Перенеси папку Animated Wall туда, где разрешена запись (например, на рабочий стол или флешку), и запусти снова.':
        'The portable version cannot save files in this folder:\n{}\n\n'
        'Move the Animated Wall folder to a writable place (for example, your Desktop or a USB drive) and open it again.',

    # чат
    'Окно чата закрыто': 'The chat window is closed',
    'Окно чата закрыто. Открыть снова?': 'The chat window is closed. Open it again?',
    'Окно чата не появилось. Попробовать ещё раз?': 'The chat window did not open. Try again?',
    'Не получилось вывести окно чата вперёд': 'Could not bring the chat window to the front',
    'Чат перекрыт, попробовать ещё раз?': 'Something covers the chat. Try again?',
    'Войди в чат справа, я подожду': 'Sign in to the chat on the right, I will wait',
    'Окно чата долго не отвечает': 'The chat window is not responding',
    'Windows не дала найти поле ввода': 'Windows did not let me find the message box',
    'Буфер обмена занят другой программой': 'Another app is using the clipboard',
    'В буфере обмена появилось что-то другое, вставка остановлена': 'Something else got into the clipboard, so I stopped pasting',
    'Не получилось записать буфер обмена': 'Could not write to the clipboard',
    'Windows не приняла нажатие клавиш': 'Windows did not accept the key presses',
    'Просьба уже в чате. Нажми Enter': 'The request is already in the chat. Press Enter',
    'Остановлено по Esc': 'Stopped with Esc',
    'В чате уже есть твой текст. Отправь или сотри его': 'Your own text is already in the chat. Send it or delete it',
    'Вставка сорвалась': 'Pasting failed',
    '{}. Попробовать ещё раз?': '{}. Try again?',
    'остановлено клавишей Esc': 'stopped with the Esc key',
    'нужен Edge или Chrome: чат открывается в нём': 'Edge or Chrome is needed: the chat opens in it',
    'чат не справился и после двух исправлений. Опиши обои попроще или возьми другой чат':
        'the chat could not do it even after two fixes. Describe a simpler wallpaper or pick another chat',
    '{} не рисует картинки. Выбери ChatGPT или Gemini': '{} does not draw pictures. Choose ChatGPT or Gemini',

    # своя модель на этом компьютере
    'Своя модель': 'Your model',
    'модель по этому адресу не отвечает': 'the model at this address does not answer',
    'Модель не отвечает. Попробовать ещё раз?': 'The model does not answer. Try again?',
    'эта модель не видит картинок. Возьми ту, что их понимает': 'this model cannot see pictures. Pick one that can',
    'модель ответила ошибкой: {}': 'the model answered with an error: {}',
    'модель не справилась и после двух исправлений. Опиши обои попроще или возьми модель посильнее':
        'the model could not do it even after two fixes. Describe a simpler wallpaper or pick a stronger model',

    'Wallpaper Engine не нашлась': 'Wallpaper Engine is not found',
    'Запись об этих обоях в Wallpaper Engine испорчена. Если они уже в Мастерской, новая публикация создаст там второй предмет. Сделать запись заново?':
        'The Wallpaper Engine record of this wallpaper is broken. If it is already in the Workshop, publishing again will create a second item there. Make a new record?',
    'запись об этих обоях в Wallpaper Engine испорчена. Вернись назад и поставь обои ещё раз':
        'the Wallpaper Engine record of this wallpaper is broken. Go back and add the wallpaper again',
    '1 из 2.': '1 of 2.', '2 из 2.': '2 of 2.', 'Нажми «{}»': 'Press “{}”', 'Меню «{}», «{}», потом «{}»': 'Menu “{}”, “{}”, then “{}”',
    'окно Wallpaper Engine не открылось. Щёлкни два раза по её значку у часов': 'the Wallpaper Engine window did not open. Double-click its icon near the clock',
    'Чат ответил? Нажми «Копировать»': 'Has the chat answered? Press “Copy”',
    'Чат ответил? Нажми «Копировать» или «Скачать»': 'Has the chat answered? Press “Copy” or “Download”',

    # файлы
    'файл больше 1 МБ': 'the file is larger than 1 MB',
    'эта картинка не открывается. Подойдут PNG, JPG и WebP': 'this picture does not open. PNG, JPG and WebP will work',
    'эта картинка слишком большая. Уменьши её до 12000 точек в ширину': 'this picture is too large. Make it 12000 pixels wide or smaller',
    'не могу записать обои в папку {}: {}': 'could not write the wallpaper to the {} folder: {}',

    # проверка. Эти же слова уходят в чат, когда он чинит обои
    'для проверки нужен Edge или Chrome': 'Edge or Chrome is needed to check the wallpaper',
    'Браузер для проверки обоев не запустился. Попробовать ещё раз?': 'The browser that checks the wallpaper did not start. Try again?',
    'файл пришёл не до конца': 'the file is cut off',
    'код обращается в интернет': 'the code uses the internet',
    'код обращается к файлам на диске': 'the code uses files on the disk',
    'код просит камеру, микрофон, геолокацию или другие права': 'the code asks for the camera, microphone, location or other permissions',
    'код открывает окна или уводит на другую страницу': 'the code opens windows or leads to another page',
    'код скачивает файлы': 'the code downloads files',
    'в обои вставлена чужая страница': 'another page is embedded in the wallpaper',
    '{}: строка {}, {}': '{}: line {}, {}',
    '{} или выполняет запрещённый код: {}': '{} or runs forbidden code: {}',
    'в файле нет блока настроек aw-settings': 'the file has no aw-settings block',
    'блок настроек aw-settings не читается как JSON: {}, строка {}': 'the aw-settings block is not valid JSON: {}, line {}',
    'в блоке настроек aw-settings нет раздела properties': 'the aw-settings block has no properties section',
    'настройка {} неизвестного вида {}, нужны slider, color или checkbox': 'setting {} has an unknown type {}, use slider, color or checkbox',
    'имя настройки «{}» должно быть латиницей без пробелов': 'the setting name "{}" must use Latin letters without spaces',
    'у ползунка {} неверные числа value, min и max': 'slider {} has wrong value, min and max numbers',
    'у цвета {} значение должно быть вида #RRGGBB': 'the value of color {} must look like #RRGGBB',
    'обои зависли или закрылись при проверке: {}': 'the wallpaper froze or closed during the check: {}',
    'обои не загрузились за 40 секунд': 'the wallpaper did not load in 40 seconds',
    'нет функции livelyPropertyListener, настройки не работают': 'there is no livelyPropertyListener function, the settings do not work',
    'экран пустой: через 3 секунды на нём ничего нет': 'the screen is empty: nothing on it after 3 seconds',
    'ничего не движется': 'nothing moves',
    'ошибка при настройке {}: {}': 'error in setting {}: {}',
    'ошибка при запуске: {}, строка {}': 'error at start: {}, line {}',
    'ошибка, когда настройка «{}» ({}) равна {}: {}': 'error when the setting "{}" ({}) is {}: {}',
    'ошибка на ходу: {}': 'error while running: {}',
    'в ответе нет ни одного движения из списка': 'the answer has no motion from the list',
    'ответ оборван или это не JSON': 'the answer is cut off or is not JSON',
    'движение не подогналось под картинку: {}': 'could not fit the motion to the picture: {}',
    'обои упали два раза подряд. Попробуй другую версию': 'the wallpaper crashed twice in a row. Try another version',

    # подписи внутри обоев
    'Живые обои': 'Live wallpaper',
    'Живая картинка': 'Living picture',
    'Сделано в Animated Wall.': 'Made with Animated Wall.',
    'Вода': 'Water', 'Облака': 'Clouds', 'Звёзды': 'Stars', 'Дождь': 'Rain', 'Снег': 'Snow', 'Огонь': 'Fire', 'Свет': 'Light',
    'Пар': 'Steam', 'Туман': 'Fog', 'Ветки': 'Branches', 'Лучи': 'Rays', 'Молнии': 'Lightning', 'Огоньки': 'Glow', 'Огни': 'Lights',
    'Скорость': 'Speed', 'Глубина': 'Depth', 'Сочность': 'Vividness', 'Под музыку': 'React to music',

    # что программа нашла на картинке сама и что умеет добавить
    'Небо': 'Sky', 'Луна': 'Moon', 'Солнце': 'Sun', 'Море': 'Sea', 'Лампа': 'Lamp', 'Свеча': 'Candle', 'Гирлянда': 'Fairy lights', 'Свет в окнах': 'Lit windows',
    'Деревья': 'Trees', 'Растения': 'Plants', 'Шторы': 'Curtains', 'Флаги': 'Flags', 'Лодка': 'Boat', 'Вывески': 'Signs',
    'Дыхание': 'Breathing', 'Дыхание человека': 'Person breathing', 'Дыхание животного': 'Animal breathing', 'Грудь': 'Chest', 'Руки': 'Arms', 'Бёдра': 'Hips', 'Ноги': 'Legs', 'Взгляд за мышкой': 'Eyes follow the mouse', 'Моргание': 'Blinking', 'Волосы': 'Hair', 'Одежда': 'Clothes',
    'Дождь за окном': 'Rain outside', 'Снег за окном': 'Snow outside', 'Светлячки': 'Fireflies', 'Пылинки': 'Dust', 'Луч': 'Beam of light', 'Молния': 'Lightning',
    'Спросить у чата': 'Ask the chat',

    # «Взять готовую» (gallery.py)
    'картинка не скачалась. Попробуй ещё раз или возьми другую': 'the picture did not download. Try again or pick another one',
    'Без названия': 'Untitled', 'права у автора': 'rights belong to the author', '«{}»': '“{}”',
    'Картинка: {}': 'Picture: {}', 'Лицензия: {}': 'Licence: {}', 'Движение добавлено в Animated Wall.': 'Motion added in Animated Wall.', 'Обои под той же лицензией.': 'The wallpaper is under the same licence.',

    # чего на картинке не было (things.py)
    'Лепестки': 'Petals', 'Листья': 'Leaves', 'Перья': 'Feathers', 'Конфетти': 'Confetti', 'Сердечки': 'Hearts', 'Бабочки': 'Butterflies', 'Птицы': 'Birds',
    'Пузыри': 'Bubbles', 'Блёстки': 'Glitter', 'Искры': 'Sparks', 'Пушинки': 'Fluff', 'Северное сияние': 'Northern lights', 'Радуга': 'Rainbow', 'Звездопад': 'Shooting stars',
}

DE = {
    # окно не открылось
    'Для окна нужен Microsoft Edge WebView2, а на этом компьютере его нет. Он бесплатный.\n\n'
    'Открыть страницу Microsoft, где его скачать?':
        'Für das Fenster wird Microsoft Edge WebView2 benötigt, ist aber auf diesem Computer nicht installiert. Es ist kostenlos.\n\n'
        'Die Microsoft-Seite zum Herunterladen öffnen?',
    'Animated Wall не смогла открыть своё окно. Перезагрузи компьютер и попробуй ещё раз.\n\n':
        'Animated Wall konnte sein Fenster nicht öffnen. Starte den Computer neu und versuche es erneut.\n\n',
    'Портативная версия не может сохранять файлы в папке:\n{}\n\n'
    'Перенеси папку Animated Wall туда, где разрешена запись (например, на рабочий стол или флешку), и запусти снова.':
        'Die portable Version kann in diesem Ordner keine Dateien speichern:\n{}\n\n'
        'Verschiebe den Ordner Animated Wall an einen Ort mit Schreibrechten (zum Beispiel auf den Desktop oder einen USB-Stick) und starte das Programm erneut.',

    # чат
    'Окно чата закрыто': 'Das Chat-Fenster ist geschlossen',
    'Окно чата закрыто. Открыть снова?': 'Das Chat-Fenster ist geschlossen. Erneut öffnen?',
    'Окно чата не появилось. Попробовать ещё раз?': 'Das Chat-Fenster wurde nicht geöffnet. Erneut versuchen?',
    'Не получилось вывести окно чата вперёд': 'Das Chat-Fenster ließ sich nicht in den Vordergrund bringen',
    'Чат перекрыт, попробовать ещё раз?': 'Etwas verdeckt den Chat. Erneut versuchen?',
    'Войди в чат справа, я подожду': 'Melde dich rechts im Chat an, das Programm wartet',
    'Окно чата долго не отвечает': 'Das Chat-Fenster reagiert nicht',
    'Windows не дала найти поле ввода': 'Windows hat das Eingabefeld nicht freigegeben',
    'Буфер обмена занят другой программой': 'Die Zwischenablage wird von einem anderen Programm genutzt',
    'В буфере обмена появилось что-то другое, вставка остановлена': 'In der Zwischenablage ist etwas anderes erschienen, das Einfügen wurde gestoppt',
    'Не получилось записать буфер обмена': 'Die Zwischenablage konnte nicht beschrieben werden',
    'Windows не приняла нажатие клавиш': 'Windows hat die Tasteneingabe nicht angenommen',
    'Просьба уже в чате. Нажми Enter': 'Die Anfrage steht schon im Chat. Drücke Enter',
    'Остановлено по Esc': 'Mit Esc gestoppt',
    'В чате уже есть твой текст. Отправь или сотри его': 'Im Chat steht schon dein eigener Text. Sende oder lösche ihn',
    'Вставка сорвалась': 'Einfügen fehlgeschlagen',
    '{}. Попробовать ещё раз?': '{}. Erneut versuchen?',
    'остановлено клавишей Esc': 'mit der Taste Esc gestoppt',
    'нужен Edge или Chrome: чат открывается в нём': 'Edge oder Chrome wird benötigt: Der Chat öffnet sich darin',
    'чат не справился и после двух исправлений. Опиши обои попроще или возьми другой чат':
        'der Chat hat es auch nach zwei Korrekturen nicht geschafft. Beschreibe einen einfacheren Hintergrund oder wähle einen anderen Chat',
    '{} не рисует картинки. Выбери ChatGPT или Gemini': '{} zeichnet keine Bilder. Wähle ChatGPT oder Gemini',

    # своя модель на этом компьютере
    'Своя модель': 'Eigenes Modell',
    'модель по этому адресу не отвечает': 'das Modell unter dieser Adresse antwortet nicht',
    'Модель не отвечает. Попробовать ещё раз?': 'Das Modell antwortet nicht. Erneut versuchen?',
    'эта модель не видит картинок. Возьми ту, что их понимает': 'dieses Modell sieht keine Bilder. Wähle eines, das Bilder versteht',
    'модель ответила ошибкой: {}': 'das Modell hat mit einem Fehler geantwortet: {}',
    'модель не справилась и после двух исправлений. Опиши обои попроще или возьми модель посильнее':
        'das Modell hat es auch nach zwei Korrekturen nicht geschafft. Beschreibe einen einfacheren Hintergrund oder wähle ein stärkeres Modell',

    'Wallpaper Engine не нашлась': 'Wallpaper Engine wurde nicht gefunden',
    'Запись об этих обоях в Wallpaper Engine испорчена. Если они уже в Мастерской, новая публикация создаст там второй предмет. Сделать запись заново?':
        'Der Eintrag für diesen Hintergrund in Wallpaper Engine ist beschädigt. Wenn er schon im Workshop ist, legt eine neue Veröffentlichung dort einen zweiten Eintrag an. Eintrag neu erstellen?',
    'запись об этих обоях в Wallpaper Engine испорчена. Вернись назад и поставь обои ещё раз':
        'der Eintrag für diesen Hintergrund in Wallpaper Engine ist beschädigt. Gehe zurück und füge den Hintergrund erneut hinzu',
    '1 из 2.': '1 von 2.', '2 из 2.': '2 von 2.', 'Нажми «{}»': 'Klicke auf „{}“', 'Меню «{}», «{}», потом «{}»': 'Menü „{}“, „{}“, dann „{}“',
    'окно Wallpaper Engine не открылось. Щёлкни два раза по её значку у часов': 'das Fenster von Wallpaper Engine wurde nicht geöffnet. Doppelklicke auf das Symbol neben der Uhr',
    'Чат ответил? Нажми «Копировать»': 'Antwort da? Klicke auf „Kopieren“',
    'Чат ответил? Нажми «Копировать» или «Скачать»': 'Antwort da? Klicke „Kopieren“ oder „Herunterladen“',

    # файлы
    'файл больше 1 МБ': 'die Datei ist größer als 1 MB',
    'эта картинка не открывается. Подойдут PNG, JPG и WebP': 'dieses Bild lässt sich nicht öffnen. PNG, JPG und WebP funktionieren',
    'эта картинка слишком большая. Уменьши её до 12000 точек в ширину': 'dieses Bild ist zu groß. Verkleinere es auf höchstens 12000 Pixel Breite',
    'не могу записать обои в папку {}: {}': 'der Hintergrund konnte nicht im Ordner {} gespeichert werden: {}',

    # проверка. Эти же слова уходят в чат, когда он чинит обои
    'для проверки нужен Edge или Chrome': 'für die Prüfung wird Edge oder Chrome benötigt',
    'Браузер для проверки обоев не запустился. Попробовать ещё раз?': 'Der Browser zur Prüfung des Hintergrunds ist nicht gestartet. Erneut versuchen?',
    'файл пришёл не до конца': 'die Datei wurde abgeschnitten',
    'код обращается в интернет': 'der Code greift auf das Internet zu',
    'код обращается к файлам на диске': 'der Code greift auf Dateien auf der Festplatte zu',
    'код просит камеру, микрофон, геолокацию или другие права': 'der Code fragt nach Kamera, Mikrofon, Standort oder anderen Rechten',
    'код открывает окна или уводит на другую страницу': 'der Code öffnet Fenster oder leitet auf eine andere Seite weiter',
    'код скачивает файлы': 'der Code lädt Dateien herunter',
    'в обои вставлена чужая страница': 'in den Hintergrund ist eine fremde Seite eingebettet',
    '{}: строка {}, {}': '{}: Zeile {}, {}',
    '{} или выполняет запрещённый код: {}': '{} oder führt verbotenen Code aus: {}',
    'в файле нет блока настроек aw-settings': 'in der Datei fehlt der Einstellungsblock aw-settings',
    'блок настроек aw-settings не читается как JSON: {}, строка {}': 'der Einstellungsblock aw-settings ist kein gültiges JSON: {}, Zeile {}',
    'в блоке настроек aw-settings нет раздела properties': 'im Einstellungsblock aw-settings fehlt der Abschnitt properties',
    'настройка {} неизвестного вида {}, нужны slider, color или checkbox': 'Einstellung {} hat den unbekannten Typ {}, erlaubt sind slider, color oder checkbox',
    'имя настройки «{}» должно быть латиницей без пробелов': 'der Einstellungsname „{}“ muss aus lateinischen Buchstaben ohne Leerzeichen bestehen',
    'у ползунка {} неверные числа value, min и max': 'Regler {} hat ungültige Zahlen für value, min und max',
    'у цвета {} значение должно быть вида #RRGGBB': 'der Wert der Farbe {} muss im Format #RRGGBB sein',
    'обои зависли или закрылись при проверке: {}': 'der Hintergrund hat sich bei der Prüfung aufgehängt oder geschlossen: {}',
    'обои не загрузились за 40 секунд': 'der Hintergrund wurde innerhalb von 40 Sekunden nicht geladen',
    'нет функции livelyPropertyListener, настройки не работают': 'die Funktion livelyPropertyListener fehlt, Einstellungen funktionieren nicht',
    'экран пустой: через 3 секунды на нём ничего нет': 'der Bildschirm ist leer: Nach 3 Sekunden ist nichts zu sehen',
    'ничего не движется': 'nichts bewegt sich',
    'ошибка при настройке {}: {}': 'Fehler bei Einstellung {}: {}',
    'ошибка при запуске: {}, строка {}': 'Fehler beim Start: {}, Zeile {}',
    'ошибка, когда настройка «{}» ({}) равна {}: {}': 'Fehler, wenn Einstellung „{}“ ({}) den Wert {} hat: {}',
    'ошибка на ходу: {}': 'Laufzeitfehler: {}',
    'в ответе нет ни одного движения из списка': 'die Antwort enthält keine Bewegung aus der Liste',
    'ответ оборван или это не JSON': 'die Antwort wurde abgeschnitten oder ist kein JSON',
    'движение не подогналось под картинку: {}': 'die Bewegung ließ sich nicht ans Bild anpassen: {}',
    'обои упали два раза подряд. Попробуй другую версию': 'der Hintergrund ist zweimal hintereinander abgestürzt. Probiere eine andere Version',

    # подписи внутри обоев
    'Живые обои': 'Live-Hintergrund',
    'Живая картинка': 'Lebendiges Bild',
    'Сделано в Animated Wall.': 'Erstellt mit Animated Wall.',
    'Вода': 'Wasser', 'Облака': 'Wolken', 'Звёзды': 'Sterne', 'Дождь': 'Regen', 'Снег': 'Schnee', 'Огонь': 'Feuer', 'Свет': 'Licht',
    'Пар': 'Dampf', 'Туман': 'Nebel', 'Ветки': 'Zweige', 'Лучи': 'Strahlen', 'Молнии': 'Blitze', 'Огоньки': 'Leuchten', 'Огни': 'Lichter',
    'Скорость': 'Geschwindigkeit', 'Глубина': 'Tiefe', 'Сочность': 'Farbkraft', 'Под музыку': 'Auf Musik reagieren',

    # что программа нашла на картинке сама и что умеет добавить
    'Небо': 'Himmel', 'Луна': 'Mond', 'Солнце': 'Sonne', 'Море': 'Meer', 'Лампа': 'Lampe', 'Свеча': 'Kerze', 'Гирлянда': 'Lichterkette', 'Свет в окнах': 'Beleuchtete Fenster',
    'Деревья': 'Bäume', 'Растения': 'Pflanzen', 'Шторы': 'Vorhänge', 'Флаги': 'Flaggen', 'Лодка': 'Boot', 'Вывески': 'Schilder',
    'Дыхание': 'Atmung', 'Дыхание человека': 'Atmung (Person)', 'Дыхание животного': 'Atmung (Tier)', 'Грудь': 'Brust', 'Руки': 'Arme', 'Бёдра': 'Hüften', 'Ноги': 'Beine', 'Взгляд за мышкой': 'Blick folgt der Maus', 'Моргание': 'Blinzeln', 'Волосы': 'Haare', 'Одежда': 'Kleidung',
    'Дождь за окном': 'Regen draußen', 'Снег за окном': 'Schnee draußen', 'Светлячки': 'Glühwürmchen', 'Пылинки': 'Staub', 'Луч': 'Lichtstrahl', 'Молния': 'Blitz',
    'Спросить у чата': 'Chat fragen',

    # «Взять готовую» (gallery.py)
    'картинка не скачалась. Попробуй ещё раз или возьми другую': 'das Bild konnte nicht heruntergeladen werden. Versuche es erneut oder wähle ein anderes',
    'Без названия': 'Ohne Titel', 'права у автора': 'Alle Rechte vorbehalten', '«{}»': '„{}“',
    'Картинка: {}': 'Bild: {}', 'Лицензия: {}': 'Lizenz: {}', 'Движение добавлено в Animated Wall.': 'Bewegung hinzugefügt mit Animated Wall.', 'Обои под той же лицензией.': 'Der Hintergrund steht unter derselben Lizenz.',

    # чего на картинке не было (things.py)
    'Лепестки': 'Blütenblätter', 'Листья': 'Blätter', 'Перья': 'Federn', 'Конфетти': 'Konfetti', 'Сердечки': 'Herzen', 'Бабочки': 'Schmetterlinge', 'Птицы': 'Vögel',
    'Пузыри': 'Blasen', 'Блёстки': 'Glitzer', 'Искры': 'Funken', 'Пушинки': 'Pollen', 'Северное сияние': 'Polarlicht', 'Радуга': 'Regenbogen', 'Звездопад': 'Sternschnuppen',
}

FILES = {code: json.loads((Path(__file__).parent / 'translations' / f'{code}.json').read_text(encoding='utf-8')) for code in ENGLISH}
TRANSLATIONS = {'en': EN, 'de': DE, **{code: file['messages'] for code, file in FILES.items()}}


def of_windows():
    """Язык самой Windows, а если на нём программа не говорит, английский."""
    code = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    return 'zh-TW' if code in TRADITIONAL else WINDOWS.get(code & 0x3FF, 'en')


def window():
    """Слова окна на этом языке. None: они и так на странице (window/words.js)."""
    return FILES[now]['window'] if now in FILES else None


def use(language=''):
    """Говорить на этом языке. Пусто: на том же, что и Windows."""
    global now
    now = language if language in LANGUAGES else of_windows()
    return now


def both(text):
    """Эта фраза на всех языках программы."""
    return (text, *(table.get(text, text) for table in TRANSLATIONS.values()))


def tr(text, *values):
    """Этот текст на языке программы. values встают на места {}."""
    table = TRANSLATIONS.get(now)
    text = table.get(text, text) if table else text
    return text.format(*values) if values else text
