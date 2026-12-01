"""Логика поведения питомца: время, потребности, реакции и отсчёт."""

from __future__ import annotations

import logging
import math
import random
import time

from PySide6.QtCore import QObject, QPoint, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap

from .agent.brain import Brain
from .agent.persona import Snapshot
from .audio import SoundPlayer
from .config import TICK_MS
from .idle import IdleMonitor
from .pet_window import PetWindow
from .schedule import ACTIONS, format_hhmm, now_minutes, today_key
from .settings import Settings
from .species import LINES, MOOD_TITLES, species_of
from .state import PetState, format_duration

log = logging.getLogger(__name__)

VOICE = {"cat": "мяу", "fox": "тяв", "dragon": "ррр", "frog": "ква",
         "meerkat": "трр", "lion": "ррр"}
# Голос вида → WAV-звук из sounds.py: кот мурлычет, лев рычит, лягушка квакает.
VOICE_SOUND = {"cat": "meow", "fox": "bark", "dragon": "growl", "frog": "croak",
               "meerkat": "chirp", "lion": "roar"}
# Звук «довольного» посапывания/бормотания тоже берётся по виду.
CONTENT_SOUND = {"cat": "purr", "fox": "bark", "dragon": "growl", "frog": "croak",
                 "meerkat": "chirp", "lion": "growl"}

# Пороги автономного сна держим согласованными: порог пробуждения не ниже
# порога засыпания, иначе питомец застревает между ними.
SLEEP_ENTER_ENERGY = 50.0
SLEEP_EXIT_ENERGY = 50.0
HUNGER_OK = 25.0

WEEKDAYS = ("понедельник", "вторник", "среда", "четверг",
            "пятница", "суббота", "воскресенье")

# Питомец не должен бубнить без остановки: реплики и звуки занятий играются не чаще,
# чем раз в SOUND_GAP секунд. Напоминания, стук и отклик на действия пользователя
# (urgent=True) играются всегда.
# Стук по экрану: три отдельных удара с паузой, а не очередь частых.
KNOCK_ROUNDS = 3
KNOCK_GAP = 5.0

SOUND_GAP = 120.0

# Занятие -> настроение, звук и реплика.
ACTIVITY_MOOD = {
    "sleep": "sleeping",
    "eating": "eating",
    "playing": "playing",
    "ball": "ball",
    "dancing": "dancing",
    "working": "working",
    "walking": "walking",
    "jumping": "jumping",
    "sick": "sick",
    "punished": "punished",
    "content": "content",
    "flowers": "flowers",
    "give_flowers": "give_flowers",
    "balloon": "balloon",
    "flirt": "flirt",
    "washing": "washing",
    "rain": "rain",
    "idea": "idea",
}
ACTIVITY_SOUND = {
    "sleep": "content",
    "eating": "eat",
    "playing": "play",
    "ball": "play",
    "dancing": "happy",
    "working": "voice",
    "walking": "voice",
    "jumping": "happy",
    "sick": "sad",
    "punished": "sad",
    "flowers": "happy",
    "give_flowers": "happy",
    "balloon": "happy",
    "flirt": "voice",
    "washing": "wash",
    "rain": "voice",
    "idea": "happy",
}
ACTIVITY_LINE = {
    "sleep": "sleeping",
    "eating": "feeding",
    "playing": "playing",
    "ball": "playing",
    "dancing": "dancing",
    "working": "working",
    "walking": "walking",
    "jumping": "jumping",
    "sick": "sick",
    "punished": "punished",
    "flowers": "flowers",
    "give_flowers": "give_flowers",
    "balloon": "balloon",
    "flirt": "flirt",
    "washing": "washing",
    "rain": "rain",
    "idea": "idea",
}
# Чем питомец может сам себя занять в свободном режиме.
AUTONOMY_POOL = ("playing", "ball", "dancing", "walking", "jumping", "working", "eating",
                 "flowers", "give_flowers", "balloon", "flirt", "washing", "rain", "idea")


class Countdown:
    """Обратный отсчёт: от простоя или запущенный вручную."""

    def __init__(self) -> None:
        self.active = False
        self.mode = "idle"
        self.total = 0.0
        self.left = 0.0
        self.finished_at = 0.0

    def start(self, seconds: float, mode: str = "idle") -> None:
        self.active = True
        self.mode = mode
        self.total = max(1.0, float(seconds))
        self.left = self.total

    def stop(self) -> None:
        self.active = False
        self.total = 0.0
        self.left = 0.0

    @property
    def progress(self) -> float:
        if self.total <= 0:
            return 0.0
        return max(0.0, min(1.0, self.left / self.total))


class PetController(QObject):
    """Связывает состояние, окно питомца, звук и системный простой."""

    state_changed = Signal()
    countdown_changed = Signal()
    level_up = Signal(int)
    settings_changed = Signal()
    reminder_fired = Signal(str)
    activity_changed = Signal(str)

    def __init__(self, settings: Settings, state: PetState, window: PetWindow,
                 sounds: SoundPlayer, idle: IdleMonitor | None = None) -> None:
        super().__init__(window)
        self.settings = settings
        self.state = state
        self.window = window
        self.sounds = sounds
        self.idle = idle or IdleMonitor()
        self.countdown = Countdown()
        self.rng = random.Random()

        self._last_tick = time.monotonic()
        self._save_accum = 0.0
        self._need_speech_at = 0.0
        self._ambient_at = 0.0
        self._idle_seen = 0.0
        self._was_idle = False
        self._knock_rounds = 0
        self._knock_at = 0.0
        self._idle_cooldown = 0.0
        self._last_stage = state.stage.key
        self._away_since: float | None = None

        # Расписание и автономная жизнь.
        self._activity: str | None = None      # текущее занятие из расписания
        self._activity_until = 0.0
        self._autonomy_at = 0.0
        self._minute_of_day = -1
        self._day_key = today_key()
        self._reminder_busy = 0.0
        self._sound_at = 0.0                   # когда разрешен следующий «обычный» звук
        self._distress_shown = False

        # ИИ-слой: без модели остаётся NullBackend и работают шаблоны.
        self.brain = Brain(self)
        self._configure_brain()

        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        self.window.petted.connect(self.pet)
        self.window.scaled.connect(self._on_window_scaled)
        self.window.moved.connect(self._on_moved)

    # --- служебное -----------------------------------------------------------
    def _voice(self) -> str:
        return VOICE.get(self.settings.species, "мяу")

    def _sound(self, name: str | None) -> str | None:
        """Подставляет голос вида вместо абстрактных «voice»/«content».

        Раньше все виды играли один и тот же набор: лягушка мурлыкала как кот,
        лев пищал как сурик. Маркеры в ACTIVITY_SOUND разрешаются здесь.
        """
        if not name:
            return None
        if name == "voice":
            return VOICE_SOUND.get(self.settings.species, "chirp")
        if name == "content":
            return CONTENT_SOUND.get(self.settings.species, "chirp")
        return name

    def speak(self, key: str, seconds: float = 5.0, sound: str | None = None,
              kind: str = "speech") -> None:
        # Напоминания, стук, приветствия при действиях — играются всегда.
        urgent = kind in ("alert", "schedule", "timer", "thought")
        now = time.monotonic()
        # Ограничиваем по интервалу только звук, а не текст: иначе питомец
        # молчит и визуально, и пользователь не видит, что он хотел сказать.
        muted = not urgent and self._sound_at > 0 and now < self._sound_at
        lines = LINES.get(key) or []
        if not lines:
            return
        # Готовая фраза из кэша отдаётся мгновенно; иначе шаблон и запрос в фон.
        text = self.brain.pop(key)
        if text is None:
            text = self.rng.choice(lines).format(voice=self._voice())
            self._ask_brain(key, text)
        self.window.show_message(text, seconds, kind)
        if muted:
            return
        resolved = self._sound(sound)
        if resolved and self.sounds.enabled:
            self.sounds.play(resolved)
        self._sound_at = now + SOUND_GAP

    # --- ИИ-слой -------------------------------------------------------------
    def _configure_brain(self) -> None:
        cfg = self.settings
        self.brain.configure(
            enabled=cfg.ai_enabled,
            backend=cfg.ai_backend,
            host=cfg.ai_host,
            model=cfg.ai_model,
            free=cfg.ai_free,
            max_chars=cfg.ai_max_chars,
        )

    def _snapshot(self) -> Snapshot:
        """Снимок для промпта: только то, что питомец действительно знает."""
        species = species_of(self.settings.species)
        stage = self.state.stage
        local = time.localtime()
        activity = None
        if self._activity:
            activity = ACTIONS.get(self._activity, (self._activity, ""))[0].lower()
        return Snapshot(
            name=self.settings.name,
            species_title=species.title,
            tagline=species.tagline,
            stage_title=stage.title,
            stage_note=stage.note,
            mood_title=MOOD_TITLES.get(self.state.mood(), ""),
            needs={
                "Сытость": float(self.state.hunger),
                "Энергия": float(self.state.energy),
                "Игры": float(self.state.fun),
                "Чистота": float(self.state.hygiene),
                "Ласка": float(self.state.affection),
            },
            idle_min=self._idle_seen / 60.0,
            hour=local.tm_hour,
            weekday=WEEKDAYS[local.tm_wday],
            activity=activity,
        )

    def _ask_brain(self, key: str, hint: str) -> None:
        if not self.brain.enabled:
            return
        self.brain.ask(key, self._snapshot(), hint)

    def _prefetch_brain(self) -> None:
        """Готовит одну фразу за тик: модель работает, пока питомец молчит."""
        if not self.brain.enabled or self.state.asleep:
            return
        intents: list[tuple[str, str]] = []
        warning = self.state.need_warning()
        if warning:
            intents.append((warning, (LINES.get(warning) or [""])[0]))
        mood = self.state.mood()
        if mood in ("happy", "excited"):
            intents.append(("happy", (LINES.get("happy") or [""])[0]))
        intents.append(("greeting", (LINES.get("greeting") or [""])[0]))
        for key in ("petting", "feeding", "playing"):
            intents.append((key, (LINES.get(key) or [""])[0]))
        self.brain.prefetch(intents, self._snapshot())

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(5.0, max(0.0, now - self._last_tick))
        self._last_tick = now
        minutes = dt / 60.0

        activity = self._resolve_activity(now)
        grew = self.state.tick(minutes, idle=self._is_user_idle(), xp=activity is None)
        if activity and not self.state.asleep:
            grew = self.state.activity(activity, minutes) or grew
        self._after_state(minutes)
        if grew:
            self._on_level_up()

        self._reset_distress()
        self._apply_activity(activity, now)
        self._update_reminders(now)
        self._update_idle(dt)
        self._update_countdown(dt)
        self._maybe_speak()
        self._prefetch_brain()

        self._save_accum += dt
        if self._save_accum >= 25.0:
            self._save_accum = 0.0
            self.save()

        self.window.refresh()
        self.state_changed.emit()

    def _after_state(self, minutes: float) -> None:
        if self.state.asleep and self.state.energy >= 99 and self._activity != "sleep":
            self.state.asleep = False
            self.speak("wake", 4.0, "happy")

    def _on_level_up(self) -> None:
        stage = self.state.stage
        if stage.key != self._last_stage:
            self._last_stage = stage.key
            self.sounds.play("levelup")
            self.speak("levelup", 6.0)
            self.window.set_mood_override("excited", 5.0)
            self.level_up.emit(self.state.level)
            self.settings_changed.emit()

    # --- расписание и автономная жизнь ---------------------------------------
    def _resolve_activity(self, now: float) -> str | None:
        """Чем питомец занят прямо сейчас.

        В режиме расписания — интервал, на который попало локальное время.
        В свободном режиме — самодеятельность, если пришло её время и потребности
        позволяют; иначе None (живёт по настроению).
        """
        minute = now_minutes()
        day = today_key()
        if day != self._day_key:
            self._day_key = day
            self._minute_of_day = -1
        changed_minute = minute != self._minute_of_day
        if changed_minute:
            self._minute_of_day = minute

        cfg = self.settings.schedule
        if cfg.by_schedule:
            action = cfg.action_at(minute)
            if action != self._activity and changed_minute:
                self._start_activity(action, now, scheduled=True)
            return action

        # Свободный режим: сон управляется состоянием, а не часами.
        if self.state.asleep:
            if self._sleep_should_end():
                self.state.wake()
                self._activity = None
                self._activity_until = 0.0
                # Не ждём конца интервала: встал ──> сразу ищем, чем заняться.
                self._autonomy_at = 0.0
                self.speak("wake", 4.0, "happy")
            else:
                return "sleep"

        # Интервал самодеятельности: занятие длится ровно до следующей смены,
        # иначе смена поведения наступает раньше, чем пользователь его увидит.
        if now >= self._autonomy_at:
            self._autonomy_at = now + cfg.autonomy_min * 60.0
            self._start_activity(self._pick_autonomy(), now, scheduled=False)
            self._activity_until = self._autonomy_at
        elif self._activity and now >= self._activity_until:
            self._activity = None

        return self._activity

    def _sleep_should_end(self) -> bool:
        """Пора вставать: энергия почти полная или другая потребность просела.

        Голод и грязь будят только достаточно отдохнувшего питомца
        (энергия >= SLEEP_EXIT_ENERGY). Пока он ниже, `_pick_autonomy()` всё
        равно отправил бы спать обратно, и цикл «уснул ──> проснулся от голода
        ──> уснул» не давал восстановиться ни энергии, ни сытости.
        """
        state = self.state
        if state.energy >= 88:
            return True
        if state.energy < SLEEP_EXIT_ENERGY:
            return False
        return state.hunger < 34 or state.hygiene < 30

    def _pick_autonomy(self) -> str | None:
        """Самостоятельный выбор занятия: от самой просевшей потребности.

        Раньше выбор делался по фиксированным порогам «< 55», и пока все
        потребности были выше них питомец не выбирал ничего — поведение не
        менялось. Теперь сравниваем потребности между собой: просела какая-то
        одна — занимаемся ею, все в норме — берём любое занятие из пула.
        """
        state = self.state
        # Дно по всем пяти потребностям: сначала показываем, что питомцу плохо
        # (болеет или стоит в углу), и только со следующего захода лечимся.
        if not self._distress_shown and self._all_needs_low():
            self._distress_shown = True
            return self.rng.choice(("sick", "punished"))
        # Голод важнее сна: сытый хотя бы на HUNGER_OK процентов, питомец
        # ложится, а голодный — сначала ест. Иначе он засыпал с hunger=0, тут же
        # вставал и не мог ни поесть, ни выспаться.
        if state.energy < SLEEP_ENTER_ENERGY and state.hunger >= HUNGER_OK:
            # Упал без сил — ложится сам; проснётся по _sleep_should_end().
            return "sleep"

        candidates: list[tuple[float, str]] = [
            (state.hunger, "eating"),
            (state.fun, self.rng.choice(("playing", "ball", "dancing"))),
            (state.hygiene, "washing"),
            (state.affection, self.rng.choice(("flirt", "give_flowers"))),
        ]
        lowest, action = min(candidates, key=lambda item: item[0])
        if lowest < 70:
            return action

        # Все потребности в норме — питомец занимает себя сам на свой вкус.
        return self.rng.choice(("walking", "jumping", "working", "flowers",
                                "balloon", "rain", "idea", "dancing"))

    def _all_needs_low(self) -> bool:
        """True, если каждая из пяти потребностей ниже 20 % — питомцу тяжело."""
        state = self.state
        return max(state.hunger, state.energy, state.fun,
                   state.hygiene, state.affection) < 20.0

    def _reset_distress(self) -> None:
        """После полного восстановления жалобу снова можно показать один раз."""
        if not self._distress_shown:
            return
        state = self.state
        if min(state.hunger, state.energy, state.fun,
               state.hygiene, state.affection) >= 40.0:
            self._distress_shown = False

    def _start_activity(self, action: str | None, now: float, scheduled: bool) -> None:
        """Реакция на смену занятия: настроение, звук, реплика."""
        self._activity = action
        if not action:
            return
        mood = ACTIVITY_MOOD.get(action, "content")
        self.window.set_mood_override(mood, 12.0)
        sound = self._sound(ACTIVITY_SOUND.get(action))
        if sound:
            self.sounds.play(sound)
        line = ACTIVITY_LINE.get(action)
        if scheduled and line:
            label = ACTIONS.get(action, (action, ""))[0].lower()
            self.window.show_message(f"По расписанию: {label}.", 3.6, kind="schedule")
        if line:
            self.speak(line, 4.0)
        self.activity_changed.emit(action)

    def _apply_activity(self, action: str | None, now: float) -> None:
        """Держит настроение занятым, пока оно не закончилось."""
        if not action or now < self._reminder_busy:
            return
        if action == "sleep":
            if not self.state.asleep:
                self.state.sleep()
            return
        mood = ACTIVITY_MOOD.get(action, "content")
        if self.window.mood_override != mood or self.window.mood_left < 2.0:
            self.window.set_mood_override(mood, 12.0)

    def _update_reminders(self, now: float) -> None:
        """Облачко-напоминание над головой в назначенное время."""
        cfg = self.settings.schedule
        if not cfg.reminders or now < self._reminder_busy:
            return
        day = today_key()
        due = cfg.due_reminders(now_minutes(), day)
        if not due:
            return
        reminder = due[0]
        cfg.mark_reminders_fired([item.id for item in due], day)
        self.settings.save()
        self._fire_thought(reminder.text, now)
        self.reminder_fired.emit(reminder.text)

    def _fire_thought(self, text: str, now: float) -> None:
        """Только облачко и звук: реплика-пузырь затёрла бы текст напоминания."""
        self._reminder_busy = now + 22.0
        self.window.show_thought(text, 19.0)
        self.sounds.play("chirp", volume=self.settings.remind_volume, boost=True)
        self.window.set_mood_override("excited", 4.0)

    def preview_reminder(self, text: str) -> None:
        """Показывает облачко сразу — для проверки из настроек."""
        self._fire_thought(str(text or "Напоминание").strip()[:80], time.monotonic())

    # --- простой и отсчёт ----------------------------------------------------
    def _is_user_idle(self) -> bool:
        return self._idle_seen >= self.settings.idle_after_min * 60

    def _update_idle(self, dt: float) -> None:
        idle_seconds = self.idle.idle_seconds()
        previous = self._idle_seen
        self._idle_seen = idle_seconds
        threshold = self.settings.idle_after_min * 60

        if previous >= 5 and idle_seconds < 1.5 and self._was_idle:
            self._on_user_return()
        self._was_idle = idle_seconds >= threshold

        if self._idle_cooldown > 0:
            self._idle_cooldown = max(0.0, self._idle_cooldown - dt)

        if not self.settings.idle_countdown or self.state.asleep:
            if self.countdown.active and self.countdown.mode == "idle":
                self._stop_countdown()
            if self.window.rage_clock_on:
                self.window.stop_rage_clock()
            return

        if idle_seconds >= threshold and not self.countdown.active and self._idle_cooldown <= 0:
            self.countdown.start(self.settings.idle_countdown_sec, "idle")
            self.countdown_changed.emit()
            self.window.start_timer(self.settings.idle_countdown_sec)
            # Часы над головой: сколько прошло с первого оповещения.
            self.window.start_rage_clock()
            self.window.show_message(
                f"Похоже, ты ушёл. Включил таймер на "
                f"{format_duration(self.settings.idle_countdown_sec)}.",
                15.0,
            )
        elif idle_seconds < threshold and self.countdown.active and self.countdown.mode == "idle":
            self._stop_countdown()
            self.window.stop_rage_clock()
            self.window.show_message("Ты вернулся — таймер отменён.", 3.0)

    def _on_user_return(self) -> None:
        self._knock_rounds = 0
        self.window.stop_rage_clock()
        if self.state.asleep:
            self.state.wake()
            self.speak("wake", 4.0, "happy")
            return
        if self.countdown.active and self.countdown.mode == "idle":
            self._stop_countdown()
        if self.state.average < 45:
            self.speak(self.state.need_warning() or "sad", 5.0, "sad")
        else:
            self.speak("greeting", 4.0, "happy")

    def _update_countdown(self, dt: float) -> None:
        if not self.countdown.active:
            return
        self.countdown.left = max(0.0, self.countdown.left - dt)
        self.window.set_timer_left(self.countdown.left)
        if self.countdown.left <= 0.0:
            self._finish_countdown()

    def _finish_countdown(self) -> None:
        mode = self.countdown.mode
        self.countdown.stop()
        self.window.stop_timer()
        self.countdown_changed.emit()
        self._start_rage()
        if mode == "idle":
            self._idle_cooldown = 75.0
            # Раньше здесь стоял сброс _knock_rounds = 0, и очередь стука
            # обнулялась сразу после запуска: оставался только первый удар.
            # Повторный стук запрещает не счётчик, а _idle_cooldown.

    def _start_rage(self) -> None:
        # Стук и реплика звучат дольше и на громкости напоминаний: их должно
        # быть слышно даже когда остальные звуки почти не слышны.
        # Три удара с паузой 5 секунд: частые стуки сливались в один шум.
        # Первый удар здесь, остальные — из _maybe_speak по KNOCK_GAP.
        self._knock_rounds = KNOCK_ROUNDS - 1
        self._knock_at = time.monotonic() + KNOCK_GAP
        self.window.set_mood_override("knocking", 18.0)
        self.window.knock(14.5)
        self._play_knock()
        self.speak("timer_done", 15.0, None, kind="alert")

    def _play_knock(self) -> None:
        """Удар по стеклу: всегда на громкости напоминаний, поверх общей."""
        self.sounds.play("knock", volume=self.settings.remind_volume, boost=True)

    def _stop_countdown(self) -> None:
        if self.countdown.active:
            self.countdown.stop()
            self.window.stop_timer()
            self.countdown_changed.emit()
        if self.window.rage_clock_on:
            self.window.stop_rage_clock()

    def start_countdown(self, seconds: float, mode: str = "manual") -> None:
        self.countdown.start(seconds, mode)
        self.window.start_timer(seconds)
        self.countdown_changed.emit()
        self.window.show_message(
            f"Таймер: {format_duration(seconds)}. Я постучу, когда выйдет время.",
            14.5,
            kind="timer",
        )
        self.sounds.play("chirp", volume=self.settings.remind_volume, boost=True)

    def stop_countdown(self) -> None:
        if not self.countdown.active:
            return
        self._stop_countdown()
        self.window.show_message("Таймер выключен.", 2.5)

    # --- реплики -------------------------------------------------------------
    def _maybe_speak(self) -> None:
        now = time.monotonic()
        if self.state.asleep:
            return
        # Раунды стука важнее любых пузырьков: пока питомец злится, он колотит.
        if now >= self._knock_at and self._knock_rounds > 0:
            self._knock_at = now + KNOCK_GAP
            self._knock_rounds -= 1
            self.window.knock(1.6)
            self._play_knock()
            if self._knock_rounds == 0:
                self.window.set_mood_override("angry", 4.0)
            return
        if now < self._reminder_busy:
            return  # облачко напоминания не перебиваем
        if self.window.has_message:
            return
        if now < self._need_speech_at:
            return
        warning = self.state.need_warning()
        if warning:
            self._need_speech_at = now + self.rng.uniform(35, 70)
            sound = {"hungry": "sad", "sleepy": "sad", "dirty": "wash", "bored": "play",
                     "sad": "sad"}.get(warning, "voice")
            self.speak(warning, 4.5, sound)
            return
        if now >= self._ambient_at:
            self._ambient_at = now + self.rng.uniform(90, 180)
            mood = self.state.mood()
            if mood in ("happy", "excited"):
                self.speak("happy", 4.0, "happy")

    # --- действия пользователя -----------------------------------------------
    def pet(self) -> None:
        if self.state.asleep:
            self.window.show_message("Тс-с… я сплю.", 2.5)
            return
        self.state.pet()
        self.window.set_mood_override("petting", 2.5)
        self.sounds.play(self._sound("content") or "chirp")
        self.speak("petting", 3.2)
        self.window.refresh()
        self.state_changed.emit()

    def feed(self) -> None:
        if self.state.asleep:
            self.state.wake()
        was = self.state.stage.key
        self.state.feed()
        self.window.set_mood_override("eating", 3.5)
        self.sounds.play("eat")
        self.speak("feeding", 3.5)
        self.window.refresh()
        if self.state.stage.key != was:
            self._on_level_up()
        self.state_changed.emit()

    def play(self) -> None:
        if self.state.asleep:
            self.state.wake()
        if self.state.energy < 12:
            self.window.show_message("Я слишком устал для игр. Давай поспим?", 4.0)
            self.sounds.play("sad")
            return
        was = self.state.stage.key
        self.state.play()
        self.window.set_mood_override("playing", 4.0)
        self.sounds.play("play")
        self.speak("playing", 3.5)
        self.window.refresh()
        if self.state.stage.key != was:
            self._on_level_up()
        self.state_changed.emit()

    def wash(self) -> None:
        if self.state.asleep:
            self.state.wake()
        self.state.wash()
        self.window.set_mood_override("happy", 2.5)
        self.sounds.play("wash")
        self.window.show_message("Чистенький! Спасибо.", 3.0)
        self.window.refresh()
        self.state_changed.emit()

    def toggle_sleep(self) -> None:
        if self.state.asleep:
            self.state.wake()
            self.speak("wake", 3.5, "happy")
        else:
            self.state.sleep()
            self.speak("sleeping", 3.5, self._sound("content"))
        self.window.refresh()
        self.state_changed.emit()

    def change_species(self, key: str) -> None:
        if key == self.settings.species:
            return
        self.settings.species = key
        self.state.species = key
        self.window.set_species(key)
        self.sounds.play("happy")
        species = species_of(key)
        self.window.show_message(f"Теперь я — {species.title.lower()}. Привет!", 4.5)
        self.settings.save()
        self.settings_changed.emit()

    def change_name(self, name: str) -> None:
        name = name.strip()[:18] or "Koda"
        self.settings.name = name
        self.state.name = name
        self.settings.save()
        self.settings_changed.emit()
        self.window.show_message(f"Меня зовут {name}. Красиво!", 3.5)

    def change_scale(self, scale: float) -> None:
        from .config import MAX_SCALE, MIN_SCALE
        scale = max(MIN_SCALE, min(MAX_SCALE, round(float(scale), 2)))
        self.settings.scale = scale
        self.window.set_scale(scale)
        self.settings.save()
        self.settings_changed.emit()

    def _on_window_scaled(self, scale: float) -> None:
        self.settings.scale = round(scale, 2)
        self.settings.save()
        self.settings_changed.emit()

    def _on_moved(self, pos: QPoint) -> None:
        self.settings.pos = [pos.x(), pos.y()]
        self.settings.save()

    def apply_settings(self, new: Settings) -> None:
        """Применяет изменённые настройки к окну и звуку."""
        species_changed = new.species != self.settings.species
        mode_changed = new.schedule.mode != self.settings.schedule.mode
        self.settings = new
        if mode_changed:
            # Режим жизни сменился: пересчитать занятие на ближайшем тике.
            self._minute_of_day = -1
            self._activity = None
            self._activity_until = 0.0
            self.window.set_mood_override(None, 0.0)
        self.sounds.set_enabled(new.sounds)
        self.sounds.set_volume(new.volume)
        self.sounds.set_device(new.audio_device)
        self.window.settings = new
        self.window.set_always_on_top(new.always_on_top)
        if species_changed:
            self.window.set_species(new.species)
            self.state.species = new.species
        if abs(new.scale - self.window.scale) > 1e-3:
            self.window.set_scale(new.scale)
        if not new.idle_countdown and self.countdown.active and self.countdown.mode == "idle":
            self._stop_countdown()
        if not new.show_timer and self.window.timer_active:
            self.window.update()
        self.window.state.name = new.name
        self._configure_brain()
        new.save()
        self.settings_changed.emit()

    def save(self) -> None:
        self.state.save()
        self.settings.save()

    def shutdown(self) -> None:
        self._timer.stop()
        self.brain.shutdown()
        self.settings.pos = [self.window.x(), self.window.y()]
        self.state.save()
        self.settings.save()

    # --- запуск --------------------------------------------------------------
    def start(self) -> None:
        away = max(0.0, time.time() - self.state.last_saved)
        self.window.restore_position()
        if away > 3 * 3600:
            self.speak("greeting_long", 6.0, "happy")
        else:
            self.speak("greeting", 4.5, "happy")
        self.state_changed.emit()

    def icon(self, size: int = 64) -> QIcon:
        from .render import render_pixmap
        pixmap: QPixmap = render_pixmap(species_of(self.settings.species), self.state.stage,
                                        "happy", size)
        return QIcon(pixmap)

    def summary(self) -> str:
        stage = self.state.stage
        mood = MOOD_TITLES.get(self.state.mood(), "")
        return (f"{self.settings.name} · {stage.title} · ур. {self.state.level} · {mood}")


def mood_line(state: PetState) -> str:
    """Короткое описание настроения для трея и подсказок."""
    return MOOD_TITLES.get(state.mood(), "")


def human_minutes(minutes: float) -> str:
    if minutes < 60:
        return f"{int(round(minutes))} мин"
    hours = minutes / 60
    return f"{hours:.1f} ч"


_ = math
