# Урок 5. Пишемо свій перший інструмент

!!! abstract "Мета уроку"
    Написати власний інструмент, підключити його до агента й перевірити
    тестом. А заодно зрозуміти, чому опис інструмента важить більше, ніж
    його код.

![First Tool](../assets/images/first-tool.webp)

У [четвертому уроці](04-the-agent-loop.uk.md) ми бачили, як помилка
інструмента повертається моделі. Там же з’ясувалося, що разом із текстом
помилки модель отримує коди кольорів терміналу. У цьому уроці ми це
виправимо, але спочатку напишемо інструмент, якого в агента ще немає:
`unix_time`.

## 5.1 Що таке Unix time

Unix time — кількість секунд, що минули від 1 січня 1970 року,
00:00:00 UTC. Цей момент називають епохою Unix. Подивитися поточне
значення можна в терміналі Linux чи macOS:

```bash
date +%s
```

```text
1796307188
```

Назад у дату число перетворює `date -u -d @…` (на macOS — `date -u -r …`):

```bash
date -u -d @1764763262
```

```text
середа, 3 грудня 2025 12:01:02 +0000
```

Навіщо зберігати час числом? Бо воно однакове в Києві й Токіо: у Unix
time немає часових поясів. Два моменти легко порівняти, а щоб дізнатися
тривалість, досить відняти одне число від іншого. Тому Unix time трапляється
всюди, де час записує програма, а не людина:

- git зберігає час кожного коміту як Unix time і зсув часового поясу.
  Команда `git log -1 --format='%at %ad'` для коміту з уроком 4 в цьому
  репозиторії показує `1796304218 Thu Dec 3 15:23:38 2026 +0200`;
- час зміни файлу: `stat -c %Y файл` у Linux, `os.stat(...).st_mtime`
  у Python;
- у Python `time.time()` повертає Unix time з дробовою частиною;
- в API та токенах: наприклад, заголовок `X-RateLimit-Reset` у GitHub API
  чи поле `exp` у JWT-токенах;
- у логах багатьох серверів і програм.

Дві пастки, на які можна натрапити. JavaScript (`Date.now()`) і деякі API
рахують мілісекунди, а не секунди, тому їхнє число має 13 цифр замість 10.
А 32-бітне знакове ціле вміщує Unix time лише до 19 січня 2038 року,
03:14:07 UTC. Старі програми, які так зберігають час, після цієї дати
зламаються. Це так звана «проблема 2038 року».

## 5.2 Навіщо агентові такий інструмент

Для людини перевести `1764763262` в дату — секунда в терміналі. Модель же
бачить число як кілька токенів і рахує «в голові», а ми вже знаємо, чим це
закінчується. Я поставив `qwen3:1.7b` три питання без інструмента
`unix_time`, у профілі `local` (з міркуваннями) і з `think = false`:

| Питання | Правильно | `local` | `think = false` |
|---|---|---|---|
| Переведи Unix time 1764763262 у дату й час UTC | 2025-12-03 12:01:02 | 2025-09-19 00:00:00 | викликала `current_time` і видала поточний час |
| Який Unix timestamp відповідає 24 серпня 2026 року, 09:00 UTC? | 1787562000 | 52854 | 107380 |
| Який день тижня був 15 березня 2026 року? | неділя | субота | понеділок |

З `think = false` я запускав кожне питання двічі. Відповіді іноді
відрізнялися (наприклад, у першому запуску друге питання дало
`1664448000`), але жодна не була правильною. Модель із міркуваннями ще й витратила на
друге питання 4289 вихідних токенів, рахуючи високосні роки, і все одно
помилилася приблизно на 56 років.

Коли агент читатиме логи чи історію git (це буде в уроках 6–8 і 15), такі
числа йому траплятимуться. Тоді `unix_time` стане в пригоді. Але в коді
курсу його немає: цей інструмент ви напишете самі, а чому він не став
частиною агента, видно з розділу 5.6.

## 5.3 Як влаштований `current_time`

Почнімо з готового інструмента. Ось
`src/tooled_ai_agent/tools/current_time.py` повністю:

```python
"""Tool: current date and time."""

from datetime import datetime
from zoneinfo import ZoneInfo

from ..core.tool import Tool


class CurrentTimeTool(Tool):
    name = "current_time"
    description = (
        "Returns the current date and time. "
        "Use it whenever the answer depends on today's date or the current time."
    )
    parameters = {
        "type": "object",
        "properties": {
            "timezone": {
                "type": "string",
                "description": "IANA time zone, e.g. 'Europe/Kyiv' or 'Asia/Tokyo'. "
                "Omit to use the local time of this computer.",
            }
        },
        "required": [],
    }

    def run(self, timezone: str | None = None) -> str:
        now = datetime.now(ZoneInfo(timezone)) if timezone else datetime.now().astimezone()
        return now.strftime("%Y-%m-%d %H:%M:%S %Z (%A)")
```

Чотири частини, які ми розбирали в [уроці 3](03-tools-tool-calling.uk.md):
`name`, `description`, `parameters` і метод `run()`. Зверніть увагу на дві
деталі. Друге речення `description` пояснює моделі, коли викликати
інструмент. А `run()` повертає один короткий рядок, наприклад
`2026-12-03 14:41:51 EET (Thursday)`, і в ньому вже є день тижня. Модель
не мусить визначати його сама.

## 5.4 Пишемо `unix_time`

Інструмент має вміти два перетворення: число → дата і дата → число.
Можна зробити два інструменти, але кожен опис коштує токенів у кожному
запиті (розділ 5.6), тому зробимо один із двома необов’язковими
параметрами. Створіть файл `src/tooled_ai_agent/tools/unix_time.py`:

```python
from datetime import UTC, datetime

from ..core.tool import Tool


class UnixTimeTool(Tool):
    name = "unix_time"
    description = (
        "Converts a Unix timestamp to a date or a date to a Unix timestamp. "
        "Pass exactly one of 'timestamp' or 'date'. The result always has the timestamp, "
        "the UTC date and the weekday. Use it for any timestamp conversion and to find "
        "the weekday of a date; do not calculate these yourself. "
        "For the current date and time use current_time instead."
    )
    parameters = {
        "type": "object",
        "properties": {
            "timestamp": {
                "type": "integer",
                "description": "Seconds since 1970-01-01 00:00 UTC, e.g. 1764763262",
            },
            "date": {
                "type": "string",
                "description": "ISO 8601 date, e.g. '2026-08-24T09:00' or "
                "'2026-08-24T09:00+03:00'. Without a time zone it is treated as UTC.",
            },
        },
        "required": [],
    }

    def run(self, timestamp: int | None = None, date: str | None = None) -> str:
        if (timestamp is None) == (date is None):
            raise ValueError("pass exactly one of 'timestamp' or 'date'")
        if timestamp is not None:
            dt = datetime.fromtimestamp(int(timestamp), UTC)
        else:
            dt = datetime.fromisoformat(date)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
        dt = dt.astimezone(UTC)
        # The same answer in both directions: "1787562000 = 2026-08-24 09:00:00 UTC (Monday)"
        return f"{int(dt.timestamp())} = {dt:%Y-%m-%d %H:%M:%S} UTC ({dt:%A})"
```

Що тут варто помітити:

- `"required": []` — обидва параметри необов’язкові. JSON Schema не вміє
  просто сказати «рівно один із двох», тому ми пишемо це словами в
  `description` і перевіряємо в `run()`.
- Якщо параметрів немає або їх два, `run()` кидає `ValueError`. Ловити його
  не треба: реєстр перетворить виняток на текст і поверне моделі, як у
  [уроці 4](04-the-agent-loop.uk.md).
- Результат однаковий в обидва боки:
  `1787562000 = 2026-08-24 09:00:00 UTC (Monday)`. У першій версії
  перетворення дата → число повертало саме число. Модель отримувала
  правильний timestamp, а день тижня потім однаково вигадувала. Тепер усе
  потрібне є в одному рядку.

Щоб інструмент можна було імпортувати, додайте його в
`src/tooled_ai_agent/tools/__init__.py`:

```python
from .unix_time import UnixTimeTool
```

і зареєструйте в `src/tooled_ai_agent/cli.py`:

```python
tools = ToolRegistry([CalculatorTool(), CurrentTimeTool(), UnixTimeTool()])
```

Перезапустіть `tooled` і перевірте `/tools`:

```text
  calculator    Calculates an arithmetic expression.
  current_time  Returns the current date and time.
  unix_time     Converts a Unix timestamp to a date or a date to a Unix timestamp.
Details: /tools <name>
```

## 5.5 Чому опис важливіший за код

Код `run()` модель ніколи не бачить. Вона знає про інструмент лише те, що
написано в `name`, `description` і `parameters`. Щоб перевірити, наскільки
це важливо, я замінив опис на коротке `"Converts Unix time."` і поставив
ті самі три питання з `think = false`:

```text
❯ Переведи Unix time 1764763262 у дату й час UTC.
  ⎿ unix_time({'date': '2026-08-24T09:00'}) → 1787562000 = 2026-08-24 09:00:00 UTC (Monday)

● Датою і часом UTC є 2026-08-24 09:00:00.
```

Модель викликала інструмент, але передала не своє число, а дату з
прикладу в описі параметра `date`. І чесно переказала результат. Інструмент
спрацював правильно, а відповідь вийшла неправильна. На питання про день
тижня модель з коротким описом інструмент не викликала взагалі й відповіла
«понеділок».

З повним описом перше питання модель розв’язала правильно:

```text
  ⎿ unix_time({'timestamp': 1764763262}) → 1764763262 = 2025-12-03 12:01:02 UTC (Wednesday)

● Датою і часом UTC є 2025-12-03 12:01:02.
```

Але чесно скажу: повний опис допоміг не всюди. Ось що ще трапилося в тих
самих прогонах.

- На друге питання модель передала `{'timestamp': 'date', 'date':
  '2026-08-24T09:00'}`, отримала помилку «pass exactly one of 'timestamp'
  or 'date'» і замість нової спроби відповіла `1764763262`, тобто знову
  числом з прикладу в описі.
- Профіль `local` спершу додав параметр `timezone`, якого в `unix_time`
  немає (він є в `current_time`). Отримав помилку, виправився й наступним
  кроком дав правильну відповідь `1787562000`.
- Про день тижня модель із міркуваннями відповіла, що «серед інструментів
  немає функції для визначення дня тижня», хоча в описі прямо написано
  «to find the weekday of a date». Відповідь — середа, неправильно.
- З `think = false` модель один раз викликала інструмент, отримала
  `(Sunday)` і написала «субота». В іншому запуску інструмент не
  викликала й угадала: «неділя».

Висновки для власних інструментів:

1. Пишіть в описі, **коли** викликати інструмент і коли **не** викликати
   («For the current date and time use current_time instead»).
2. Приклади в описі параметрів мала модель може взяти за справжні
   аргументи. Обирайте приклади, які не схожі на дані з типового запиту.
3. Повертайте з інструмента все, що модель інакше спробує вгадати.
4. Мала модель і з хорошим описом помиляється. Опис підвищує шанси, але
   нічого не гарантує, тому перевіряйте інструменти на тій моделі, з якою
   працюватимете.

## 5.6 Кожен інструмент коштує токенів

Опис інструмента агент надсилає з кожним запитом, на кожному кроці
циклу, навіть якщо інструмент не потрібен. Ось вхідні токени першого кроку
для тих самих питань:

| Набір інструментів | ↑ на першому кроці |
|---|---|
| `calculator`, `current_time` | 327–338 |
| + `unix_time` з коротким описом | 472–483 |
| + `unix_time` з повним описом | 534–551 |

Повний опис `unix_time` додає близько 210 токенів до кожного кроку. Агент
відповідає на питання за два-три кроки, а розмова складається з багатьох
питань. Тому `unix_time` немає в коді курсу: для роботи з кодом він
майже не потрібен, а платити за нього довелося б у кожному запиті. Після
уроку можете залишити його у своїй копії або прибрати з `ToolRegistry`. В [уроці 9](09-system-prompt-agent-profiles-and-memory.uk.md) ми
зробимо профілі агентів, і кожен профіль матиме лише потрібні йому
інструменти.

## 5.7 Результат читає модель, а не людина

Тепер повернімося до кольорів з уроку 4. Реєстр загортав текст помилки в
`RED` і `RESET`, і модель отримувала `\u001b[31mExecution error …\u001b[0m`.
Ці самі коди потрапляли й у збережені розмови `.md`. Виправлення в
`src/tooled_ai_agent/core/tool.py` просте: реєстр повертає звичайний текст.

```python
def execute(self, name: str, args: dict[str, Any]) -> str:
    tool = self._tools.get(name)
    if tool is None:
        return f"Error: unknown tool '{name}'"
    try:
        return tool.run(**args)
    except Exception as e:
        # We return the error to the model as plain text so it can correct itself.
        # No colors here: the model reads this, not a person.
        return f"Execution error {name}: {e}"
```

Те саме в `Agent._handle_tool_call()` для аргументів, які не є JSON.
Колір лишився лише там, де текст бачить людина: рядок `⎿ …` у терміналі
тепер підсвічує помилки червоним сам.

```python
color = RED if result.startswith(("Error", "Execution error")) else GRAY
print(f"  {GRAY}⎿ {name}({args}) →{RESET} {color}{result}{RESET}")
```

Правило для будь-якого інструмента: результат — короткий простий текст,
у якому є все потрібне моделі й нічого зайвого. Без кольорів, без
таблиць для очей, без цілої відповіді API, якщо з неї потрібне одне число.
Кожен символ результату — це вхідні токени на всіх наступних кроках.

## 5.8 Тест через `pytest`

Модель для перевірки інструмента не потрібна: `run()` — звичайний метод
Python. Додайте `UnixTimeTool` до імпорту на початку `tests/test_tools.py`:

```python
from tooled_ai_agent.tools import CalculatorTool, CurrentTimeTool, UnixTimeTool
```

і допишіть у кінець файлу три тести:

```python
def test_unix_time_from_timestamp():
    assert UnixTimeTool().run(timestamp=1764763262) == (
        "1764763262 = 2025-12-03 12:01:02 UTC (Wednesday)"
    )


def test_unix_time_from_date():
    tool = UnixTimeTool()
    expected = "1787562000 = 2026-08-24 09:00:00 UTC (Monday)"
    assert tool.run(date="2026-08-24T09:00") == expected  # no time zone -> UTC
    assert tool.run(date="2026-08-24T12:00+03:00") == expected


def test_unix_time_needs_exactly_one_argument():
    tool = UnixTimeTool()
    with pytest.raises(ValueError):
        tool.run()
    with pytest.raises(ValueError):
        tool.run(timestamp=0, date="1970-01-01")
```

Другий тест перевіряє, що дата з поясом `+03:00` дає те саме число, що й
дата в UTC на три години раніше. Саме в такому місці легко помилитися.
Запуск (вивід скорочено):

```bash
pytest tests/test_tools.py -k unix -v
```

```text
tests/test_tools.py::test_unix_time_from_timestamp PASSED                [ 33%]
tests/test_tools.py::test_unix_time_from_date PASSED                     [ 66%]
tests/test_tools.py::test_unix_time_needs_exactly_one_argument PASSED    [100%]

======================= 3 passed, 7 deselected in 0.02s ========================
```

Звіряти очікувані значення найпростіше з `date -u -d @…` з розділу 5.1,
а не з відповіддю моделі.

## 5.9 Практика

1. Якщо ви ще не зробили цього в розділі 5.4, напишіть `unix_time`,
   зареєструйте його в `cli.py` і поставте агентові три питання з
   розділу 5.2. Порівняйте відповіді з таблицею.
2. Замініть `description` на `"Converts Unix time."`, перезапустіть агента
   й повторіть. Подивіться в `/debug`, які аргументи передає модель.
   Порівняйте `↑` першого кроку з повним описом.
3. Напишіть власний інструмент:
    - `exchange_rate` — курс валюти з відкритого API НБУ:
      `https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?valcode=USD&json`;
    - або `get_weather` — поточна температура з Open-Meteo:
      `https://api.open-meteo.com/v1/forecast?latitude=50.45&longitude=30.52&current=temperature_2m`.

    API повертає JSON з кількома полями. Подумайте, який короткий рядок
    повернути моделі, і що буде, якщо мережа недоступна.
4. Напишіть для свого інструмента тест. Підказка: тест не повинен ходити
   в інтернет, тому винесіть розбір відповіді API в окрему функцію й
   перевіряйте її на збереженому прикладі JSON.

У [наступному уроці](06-reading-and-searching-files.uk.md) агент отримає
інструменти, які залишаться з ним до кінця курсу: читання файлів і пошук
у проєкті.

---

[← До плану курсу](../index.uk.md)
