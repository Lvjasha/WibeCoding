"""Виды питомцев, стадии роста и их палитры."""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtGui import QColor


@dataclass(frozen=True)
class Palette:
    fur: str
    fur_dark: str
    fur_light: str
    belly: str
    accent: str
    accent_soft: str
    inner_ear: str
    eye: str
    line: str

    def color(self, key: str) -> QColor:
        return QColor(getattr(self, key))


@dataclass(frozen=True)
class Stage:
    key: str
    title: str
    min_level: int
    head_scale: float
    body_scale: float
    detail: float
    note: str
    gray: float = 0.0        # 0..1 — насколько шерсть поседела
    wrinkle: float = 0.0     # 0..1 — морщинки и прищур
    slump: float = 0.0       # 0..1 — сгорбленность


@dataclass(frozen=True)
class Species:
    key: str
    title: str
    emoji: str
    palette: Palette
    tagline: str
    voice: str
    ear: str
    tail: str
    body: str = "quad"       # quad | stand | frog
    extras: tuple[str, ...] = field(default_factory=tuple)


STAGES: tuple[Stage, ...] = (
    Stage("baby", "Малыш", 0, 1.22, 0.74, 0.30,
          "Огромная голова, пухлые щёки и косолапая походка — самый милый возраст."),
    Stage("teen", "Подросток", 3, 1.04, 0.92, 0.68,
          "Вытянулся, но ещё неуклюжий: прыгает, вертится и всё пробует."),
    Stage("adult", "Взрослый", 7, 0.92, 1.10, 1.0,
          "Спокойный, гордый и очень преданный. Полная уверенность в лапах."),
    Stage("old", "Старый", 12, 0.90, 1.02, 1.0,
          "Поседел, ходит медленно и мудро. Морщинки у глаз и лёгкая сутулость.",
          gray=0.85, wrinkle=0.7, slump=0.55),
)

SPECIES: dict[str, Species] = {
    "cat": Species(
        key="cat",
        title="Котёнок",
        emoji="🐱",
        palette=Palette(
            fur="#8d9bb8",
            fur_dark="#6b7896",
            fur_light="#aab7d2",
            belly="#e6ebf7",
            accent="#5b6b8f",
            accent_soft="#c7d1e6",
            inner_ear="#e9a8b8",
            eye="#2b3a57",
            line="#3c4864",
        ),
        tagline="Мурчит, когда всё хорошо, и требует внимания громче всех.",
        voice="meow",
        ear="cat",
        tail="cat",
        body="quad",
        extras=("whiskers", "stripes"),
    ),
    "fox": Species(
        key="fox",
        title="Лисёнок",
        emoji="🦊",
        palette=Palette(
            fur="#e8894a",
            fur_dark="#c96a2f",
            fur_light="#f5a86c",
            belly="#fdf1e2",
            accent="#a9502a",
            accent_soft="#f7d3b4",
            inner_ear="#fbe4d3",
            eye="#3a2417",
            line="#7a3d1f",
        ),
        tagline="Хитрый и ласковый: обожает играть и прятать вкусности.",
        voice="bark",
        ear="fox",
        tail="fox",
        body="stand",
        extras=("cheeks", "white_tip"),
    ),
    "dragon": Species(
        key="dragon",
        title="Дракончик",
        emoji="🐲",
        palette=Palette(
            fur="#57b79b",
            fur_dark="#3d9179",
            fur_light="#7fd3b8",
            belly="#e2f6ec",
            accent="#2f7a67",
            accent_soft="#bfe9da",
            inner_ear="#cfe9df",
            eye="#1f3d35",
            line="#28594c",
        ),
        tagline="Маленький, но гордый. Копит силы, чтобы однажды взлететь.",
        voice="growl",
        ear="dragon",
        tail="dragon",
        body="quad",
        extras=("horns", "wings", "spikes"),
    ),
    "frog": Species(
        key="frog",
        title="Лягушонок",
        emoji="🐸",
        palette=Palette(
            fur="#5cb83f",
            fur_dark="#3d8f2c",
            fur_light="#8ed86a",
            belly="#eaf6b0",
            accent="#2f7a24",
            accent_soft="#bfe89a",
            inner_ear="#cfe9a0",
            eye="#20421a",
            line="#2c6622",
        ),
        tagline="Прыгучий и весёлый. Обожает купаться и ловить мух.",
        voice="chirp",
        ear="none",
        tail="none",
        body="frog",
        extras=("bulging_eyes", "wide_mouth", "webbed"),
    ),
    "meerkat": Species(
        key="meerkat",
        title="Сурикат",
        emoji="🦡",
        palette=Palette(
            fur="#d9a866",
            fur_dark="#a9713c",
            fur_light="#ecd0a0",
            belly="#f8ecd4",
            accent="#5a3a22",
            accent_soft="#e4c79a",
            inner_ear="#d8b487",
            eye="#241610",
            line="#7a4f2c",
        ),
        tagline="Стоит столбиком и всё вокруг контролирует. Любопытный до невозможности.",
        voice="chirp",
        ear="round",
        tail="striped",
        body="stand",
        extras=("eye_patches", "dark_hands"),
    ),
    "lion": Species(
        key="lion",
        title="Лвёнок",
        emoji="🦁",
        palette=Palette(
            fur="#f2c33c",
            fur_dark="#d99b1f",
            fur_light="#ffe083",
            belly="#fdf0c8",
            accent="#b5651d",
            accent_soft="#f7dca6",
            inner_ear="#e8b57a",
            eye="#3a2410",
            line="#8a5a1e",
        ),
        tagline="Царь даже в детстве: рычит басом и распушает гриву.",
        voice="growl",
        ear="round",
        tail="cat",
        body="stand",
        extras=("mane", "tuft"),
    ),
}


def species_of(key: str) -> Species:
    return SPECIES.get(key, SPECIES["cat"])


def stage_for_level(level: int) -> Stage:
    stage = STAGES[0]
    for candidate in STAGES:
        if level >= candidate.min_level:
            stage = candidate
    return stage


def stage_index(stage: Stage) -> int:
    return STAGES.index(stage)


MOODS = (
    "happy",
    "content",
    "excited",
    "hungry",
    "sleepy",
    "sad",
    "bored",
    "dirty",
    "angry",
    "sleeping",
    "eating",
    "playing",
    "petting",
    "knocking",
    "sick",
    "dancing",
    "ball",
    "punished",
    "working",
    "walking",
    "jumping",
    "flowers",
    "give_flowers",
    "balloon",
    "flirt",
    "washing",
    "rain",
    "idea",
)

MOOD_TITLES = {
    "happy": "радостный",
    "content": "спокойный",
    "excited": "восторженный",
    "hungry": "голодный",
    "sleepy": "сонный",
    "sad": "грустный",
    "bored": "скучает",
    "dirty": "чумазый",
    "angry": "недовольный",
    "sleeping": "спит",
    "eating": "ест",
    "playing": "играет",
    "petting": "балдеет",
    "knocking": "возмущается",
    "sick": "болеет",
    "dancing": "танцует",
    "ball": "играет с мячом",
    "punished": "наказан",
    "working": "работает",
    "walking": "гуляет",
    "jumping": "прыгает",
    "flowers": "собирает цветы",
    "give_flowers": "дарит цветы",
    "balloon": "с воздушным шариком",
    "flirt": "флиртует",
    "washing": "моется",
    "rain": "гуляет под дождём",
    "idea": "идея!",
}

# Реплики по настроению: {species_voice} заменяется на звукоподражание вида.
LINES = {
    "greeting": [
        "Я вернулся! Скучал по тебе.",
        "Ты снова здесь — ура!",
        "Привет! Я никуда не уходил, честно.",
    ],
    "greeting_long": [
        "Ты пропал надолго… Я уже начал грустить.",
        "Наконец-то! Я ждал тебя целую вечность.",
        "С возвращением. Я всё это время держался.",
    ],
    "hungry": [
        "Есть хочется… {voice}!",
        "Может, перекусим? Совсем немного.",
        "Живот урчит громче меня.",
    ],
    "sleepy": [
        "Глаза слипаются…",
        "Я бы вздремнул минут пять.",
        "Ещё чуть-чуть и усну стоя.",
    ],
    "sad": [
        "Мне немного одиноко.",
        "Поиграем? Пожалуйста.",
        "Я тут совсем заскучал.",
    ],
    "dirty": [
        "Кажется, я испачкался.",
        "Пора бы помыться, да?",
        "У меня лапки в чём-то липком.",
    ],
    "bored": [
        "Тут так тихо…",
        "Может, погладишь меня?",
        "Я придумал новую игру. Начнём?",
    ],
    "happy": [
        "Как хорошо, что ты рядом!",
        "Я самый счастливый питомец.",
        "Обожаю такие моменты.",
    ],
    "angry": [
        "Эй! Ты где?!",
        "Я стучу, потому что меня игнорируют!",
        "Так нельзя! Я требую внимания!",
    ],
    "petting": [
        "Мурр… ещё разок.",
        "Вот здесь, за ушком.",
        "Я всё запомню. В хорошем смысле.",
    ],
    "feeding": [
        "Спасибо! Это было вкусно.",
        "Ещё? Ну ладно, я не гордый.",
        "Ням-ням. Ты лучший.",
    ],
    "playing": [
        "Давай ещё! Ещё раунд!",
        "Я почти поймал!",
        "Это была отличная игра.",
    ],
    "sleeping": [
        "Спокойной ночи…",
        "Разбудишь, если что-то важное.",
        "Я в домике.",
    ],
    "wake": [
        "М? Я не спал, я думал.",
        "Уже утро?",
        "Потягиваюсь… привет.",
    ],
    "levelup": [
        "Я вырос! Правда, я стал заметно взрослее?",
        "Новая стадия! Смотри, какой я.",
        "Чувствую себя старше и мудрее.",
    ],
    "timer_done": [
        "Время вышло! Ты обещал вернуться!",
        "Дзынь! Напоминание: я тут.",
        "Таймер всё. Теперь — я.",
    ],
    "sick": [
        "Что-то мне не по себе…",
        "Голова кружится. Побуду тихонько.",
        "Кажется, я простудился.",
    ],
    "dancing": [
        "Смотри, как я умею!",
        "Танцуем-танцуем!",
        "Это мой коронный номер.",
    ],
    "ball": [
        "Лови! Бросай ещё!",
        "Я поймал! Ну почти.",
        "Мяч — лучшее, что есть на свете.",
    ],
    "punished": [
        "Я стою в углу и думаю о своём поведении.",
        "Мне правда жаль. Я исправлюсь.",
        "Больше не буду. Честно-честно.",
    ],
    "working": [
        "Я занят важным делом. Не отвлекай.",
        "Работа сама себя не сделает.",
        "Тсс… у меня дедлайн.",
    ],
    "walking": [
        "Прогулка — это счастье!",
        "Топ-топ. Куда идём?",
        "Свежий воздух очень полезен.",
    ],
    "jumping": [
        "Смотри, какой прыжок!",
        "Прыг-скок! Ещё разок?",
        "Я чуть потолок не достал.",
    ],
    "flowers": [
        "Соберу-ка я букет…",
        "Тут такие красивые цветы!",
        "Один, два, три… хватит на букет.",
    ],
    "give_flowers": [
        "Это тебе! От меня, с любовью.",
        "Держи букет. Ты заслуживаешь цветов.",
        "Для тебя — самые лучшие цветы.",
    ],
    "balloon": [
        "Смотри, какой у меня шарик!",
        "Шарик летает, а я его держу.",
        "Не отпускай… то есть не дай мне его упустить!",
    ],
    "flirt": [
        "Ты сегодня особенно красивый… {voice}!",
        "Хи-хи. Я тебе нравлюсь?",
        "Цветок в зубах и я — всё для тебя.",
    ],
    "washing": [
        "Пенная ванна! Я теперь самый пушистый.",
        "Буль-буль. Пузыри — это весело.",
        "Мойтесь чаще, {voice}!",
    ],
    "rain": [
        "Кап-кап. Зонт меня спасает!",
        "Дождик — это просто небо умывается.",
        "Лужи впереди. Прыгаем?",
    ],
    "idea": [
        "О! Придумал! Потом расскажу.",
        "Есть идея! Она пока секретная.",
        "Лампочка загорелась — значит, я молодец.",
    ],
    "old": [
        "В моём возрасте нужен отдых…",
        "Раньше я прыгал выше. Намного выше.",
        "Ох, старость. Но я всё ещё здесь.",
    ],
}
