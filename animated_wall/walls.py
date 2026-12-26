"""Одни готовые обои: код, фон, настройки, название. Из этого собирается экспорт."""
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Wall:
    number: str                   # номер просьбы, с которой обои начались: по нему зовём папки
    title: str
    html: str
    settings: list = field(default_factory=list)       # wall.Setting
    description: str = ''         # для всех: его видно в библиотеке и в Steam Workshop
    background: Path | None = None
    genre: str = 'Unspecified'
    rating: str = 'Everyone'
    own: bool = False             # живая картинка на нашем движке: чужого кода в ней нет, клетка не нужна
    author: str = ''              # чья картинка, если она из чужого собрания, и на каких условиях
    licence: str = ''
