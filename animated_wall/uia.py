"""Поле ввода на странице чата: найти его через UI Automation, поставить курсор и посмотреть, есть ли в нём текст.

Окно браузера мы выводим вперёд, но курсор на странице может стоять не в поле, и тогда Ctrl+V и Enter уходят мимо.
Номера методов взяты из UIAutomationClient.h. Перенесено из другого проекта автора (Cateye-dev, MIT), добавлено
чтение длины текста в поле: по ней видно, вставилась ли просьба и ушла ли она.
"""
import ctypes
from ctypes import wintypes as W

from .winapi import GUID, VARIANT, com_method, com_release, ole32, oleaut32, user32

CLSID_CUIAutomation = '{FF48DBA4-60EF-4201-AA87-54103EEF594E}'
IID_IUIAutomation = '{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}'
UIA_ControlTypePropertyId, UIA_EditControlTypeId, UIA_ValueValuePropertyId = 30003, 50004, 30045
UIA_DocumentControlTypeId = 50030
TreeScope_Descendants, VT_I4, VT_BSTR = 4, 3, 8
# IUIAutomation: 3 CompareElements, 6 ElementFromHandle, 8 GetFocusedElement, 23 CreatePropertyCondition
# IUIAutomationElement: 3 SetFocus, 5 FindFirst, 6 FindAll, 10 GetCurrentPropertyValue, 27 IsKeyboardFocusable, 28 IsEnabled,
#   30 ClassName, 35 IsPassword, 38 IsOffscreen, 43 BoundingRectangle
# IUIAutomationElementArray: 3 Length, 4 GetElement
PP = ctypes.POINTER(ctypes.c_void_p)
UNSEEN = dict.fromkeys((0x200B, 0x2060, 0xFEFF))       # невидимые знаки: некоторые сайты держат такой в пустом поле


def _int(el, index):
    v = ctypes.c_int()
    com_method(el, index, ctypes.POINTER(ctypes.c_int))(ctypes.byref(v))
    return v.value


def _str(el, index, limit=40):
    b = ctypes.c_void_p()
    com_method(el, index, PP)(ctypes.byref(b))
    if not b.value:
        return ''
    try:
        return ctypes.wstring_at(b.value, oleaut32.SysStringLen(b.value))[:limit]
    finally:
        oleaut32.SysFreeString(b.value)


def _rect(el):
    r = W.RECT()
    com_method(el, 43, ctypes.POINTER(W.RECT))(ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def pick_field(fields, win_rect):
    """Какое поле ввода выбрать: можно поставить курсор, включено, видно, не пароль, внутри окна (допуск 2 точки).
    Из таких самое нижнее, при равенстве самое широкое. fields это [(focusable, enabled, offscreen, password, rect)].
    Возвращает номер или None."""
    left, top, right, bottom = win_rect
    ok = []
    for i, (focusable, enabled, offscreen, password, rc) in enumerate(fields):
        if (focusable and enabled and not offscreen and not password and rc[2] > rc[0]
                and rc[0] >= left - 2 and rc[1] >= top - 2 and rc[2] <= right + 2 and rc[3] <= bottom + 2):
            ok.append((rc[3], rc[2] - rc[0], i))
    return max(ok)[2] if ok else None


class FieldFocus:
    """UI Automation на один прогон. Ошибки COM это OSError. Объект живёт в той нити, где создан."""

    def __init__(self, mta=False):
        self.com = False
        try:
            ole32.CoInitializeEx(None, 0 if mta else 2)
            self.com = True                            # своя пара: close() вызовет CoUninitialize
        except OSError:
            pass                                       # эта нить уже в другой квартире COM, нормально
        self.uia, self.cond, self.fields = ctypes.c_void_p(), ctypes.c_void_p(), {}
        ole32.CoCreateInstance(ctypes.byref(GUID(CLSID_CUIAutomation)), None, 1,       # CLSCTX_INPROC_SERVER
                               ctypes.byref(GUID(IID_IUIAutomation)), ctypes.byref(self.uia))
        try:
            com_method(self.uia, 23, ctypes.c_int, VARIANT, PP)(
                UIA_ControlTypePropertyId, VARIANT(vt=VT_I4, val=UIA_EditControlTypeId), ctypes.byref(self.cond))
        except BaseException:
            self.close()
            raise

    def _pick(self, hwnd):
        """(поле или None, сколько полей ввода нашлось). Поле запоминается, прежнее освобождается."""
        el, arr, found = ctypes.c_void_p(), ctypes.c_void_p(), []
        try:
            com_method(self.uia, 6, W.HWND, PP)(hwnd, ctypes.byref(el))
            com_method(el, 6, ctypes.c_int, ctypes.c_void_p, PP)(TreeScope_Descendants, self.cond, ctypes.byref(arr))
            n = _int(arr, 3) if arr else 0
            props = []
            for i in range(n):
                e = ctypes.c_void_p()
                com_method(arr, 4, ctypes.c_int, PP)(i, ctypes.byref(e))
                found.append(e)
                try:
                    props.append((_int(e, 27), _int(e, 28), _int(e, 38), _int(e, 35), _rect(e)))
                except OSError:
                    props.append((0, 0, 1, 0, (0, 0, 0, 0)))           # свойство не прочиталось: не подходит
            r = W.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            i = pick_field(props, (r.left, r.top, r.right, r.bottom))
            if i is None:
                return None, n
            target = found.pop(i)
            old = self.fields.pop(hwnd, None)
            self.fields[hwnd] = target
            if old:
                com_release(old)
            return target, n
        finally:
            for e in found:
                com_release(e)
            com_release(arr)
            com_release(el)

    def has_input(self, hwnd):
        """Есть ли на странице поле ввода. Курсор не трогаем: так проверяем, что человек вошёл в чат."""
        target, n = self._pick(hwnd)
        return ('ok', '') if target else ('none', n)

    def focus_input(self, hwnd):
        """Найти поле и поставить в него курсор: ('ok', класс поля) или ('none', сколько полей нашлось)."""
        target, n = self._pick(hwnd)
        if not target:
            return 'none', n
        com_method(target, 3)()                        # SetFocus
        try:
            return 'ok', _str(target, 30)
        except OSError:
            return 'ok', '?'

    def field_focused(self, hwnd):
        """Курсор сейчас в поле, которое нашёл focus_input в этом окне."""
        target = self.fields.get(hwnd)
        if not target:
            return False
        f, same = ctypes.c_void_p(), W.BOOL()
        com_method(self.uia, 8, PP)(ctypes.byref(f))
        try:
            if not f:
                return False
            com_method(self.uia, 3, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(W.BOOL))(
                target, f, ctypes.byref(same))
            return bool(same.value)
        finally:
            com_release(f)

    def field_length(self, hwnd):
        """Сколько знаков сейчас в нашем поле ввода, None если узнать не вышло. Сам текст не храним. Поля на странице больше
        нет, например сайт его перерисовал: ошибка OSError."""
        target = self.fields.get(hwnd)
        if not target:
            return None
        # Сначала класс. О поле, которого нет, он даёт ошибку, а длина молча вышла бы нулевой. И по нему видно пустое поле
        # Gemini: подсказку в нём Windows считает текстом, и каждый раз она другая
        if 'ql-blank' in _str(target, 30, 200):
            return 0
        v = VARIANT()
        com_method(target, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(UIA_ValueValuePropertyId, ctypes.byref(v))
        if v.vt != VT_BSTR:
            return None
        if not v.val:
            return 0
        try:
            return len(ctypes.wstring_at(v.val, oleaut32.SysStringLen(v.val)).translate(UNSEEN).strip())
        finally:
            oleaut32.SysFreeString(v.val)

    def page_url(self, hwnd):
        """Адрес страницы в этом окне, например разговора в чате: по нему потом вернёмся к тому же разговору. Только адрес,
        сама страница нас не касается."""
        el, cond, page, v = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), VARIANT()
        try:
            com_method(self.uia, 23, ctypes.c_int, VARIANT, PP)(
                UIA_ControlTypePropertyId, VARIANT(vt=VT_I4, val=UIA_DocumentControlTypeId), ctypes.byref(cond))
            com_method(self.uia, 6, W.HWND, PP)(hwnd, ctypes.byref(el))
            com_method(el, 5, ctypes.c_int, ctypes.c_void_p, PP)(TreeScope_Descendants, cond, ctypes.byref(page))
            if not page:
                return ''
            com_method(page, 10, ctypes.c_int, ctypes.POINTER(VARIANT))(UIA_ValueValuePropertyId, ctypes.byref(v))
            if v.vt != VT_BSTR or not v.val:
                return ''
            try:
                return ctypes.wstring_at(v.val, oleaut32.SysStringLen(v.val))[:2000]
            finally:
                oleaut32.SysFreeString(v.val)
        finally:
            for o in (page, cond, el):
                com_release(o)

    def close(self):
        for e in self.fields.values():
            try:
                com_release(e)
            except OSError:
                pass
        self.fields = {}
        for o in (self.cond, self.uia):
            try:
                com_release(o)
            except OSError:
                pass
        self.cond = self.uia = None
        if self.com:
            self.com = False
            ole32.CoUninitialize()
