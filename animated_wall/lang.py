"""Язык программы. Русский текст стоит прямо в коде и служит ключом, английский лежит здесь.

Слова окна в window/words.js, просьбы в чат в prompts_ru.py и prompts_en.py. Новый язык: по такому же набору в трёх местах.
"""
import ctypes

LANGUAGES = {'ru': 'Русский', 'en': 'English'}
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


def of_windows():
    """Язык самой Windows. Русский или, для всех остальных, английский."""
    return 'ru' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x19 else 'en'


def use(language=''):
    """Говорить на этом языке. Пусто: на том же, что и Windows."""
    global now
    now = language if language in LANGUAGES else of_windows()
    return now


def both(text):
    """Эта фраза на обоих языках."""
    return text, EN.get(text, text)


def tr(text, *values):
    """Этот текст на языке программы. values встают на места {}."""
    text = EN.get(text, text) if now == 'en' else text
    return text.format(*values) if values else text
