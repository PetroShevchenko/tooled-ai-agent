# Урок 6. Читання файлів і пошук

!!! abstract "Мета уроку"
    Дати агентові чотири інструменти для роботи з файлами проєкту:
    `list_files`, `read_file`, `find_files` і `search_files`. Усі вони
    лише читають і не виходять за межі робочої папки.

![Читання файлу](../assets/images/read-file-tool.png)

Досі агент умів рахувати й дивитися на годинник. Спитайте його «Як
влаштований цей проєкт?», і він відповість, але з голови: файлів він не
бачить. У цьому уроці агент отримає інструменти, які залишаться з ним до
кінця курсу. Git-асистент в уроці 15 читатиме ними код перед змінами.

Код уроку лежить у `src/tooled_ai_agent/tools/`: по файлу на інструмент
і спільний `sandbox.py`.

## 6.1 Чому не одна команда shell

Можна було б дати моделі один інструмент `run_command` і дозволити їй
викликати `ls`, `cat` і `grep`. Такий інструмент буде в
[уроці 8](08-running-commands-and-tests.uk.md), але з підтвердженням
кожної команди. Для читання файлів я зробив окремі інструменти, і на те
є три причини. Жоден із них нічого не змінює на диску. Кожен перевіряє
шлях перед тим, як щось прочитати. А розмір результату обмежений у коді,
тож одна відповідь `cat` на мегабайт логів не заб’є контекст моделі.

| Інструмент | Аналог | Параметри | Що повертає |
|---|---|---|---|
| `list_files` | `ls` | `path` | вміст однієї папки, розміри файлів |
| `read_file` | `cat -n` | `path`, `offset` | рядки файлу з номерами, до 200 за раз |
| `find_files` | `find -name` | `pattern`, `path` | шляхи файлів, чиє ім’я підходить під шаблон |
| `search_files` | `grep -rn` | `query`, `path` | рядки з текстом у форматі `файл:рядок: текст` |

Обов’язкові лише `read_file.path`, `find_files.pattern` і
`search_files.query`. Решту модель може не передавати.

## 6.2 Пісочниця: тільки робоча папка

Модель передає шлях рядком, і цей рядок може бути будь-яким: `../../.ssh/id_rsa`,
`/etc/passwd`. Тому кожен інструмент спершу проганяє шлях через
`safe_path()` з `src/tooled_ai_agent/tools/sandbox.py`:

```python
def safe_path(root: Path, path: str) -> Path:
    """Turns a path from the model into an absolute path inside root.

    resolve() expands "..", and symlinks, so neither "../../etc"
    nor a link pointing outside can escape the sandbox.
    """
    root = root.resolve()
    full = (root / path).resolve()
    if not full.is_relative_to(root):
        raise ValueError(f"Access denied: '{path}' is outside the working directory.")
    return full
```

Тут працюють дві речі. `resolve()` розкриває `..` і символічні посилання
й повертає справжній шлях на диску. А `is_relative_to()` перевіряє, що
цей шлях усе ще всередині `root`. Абсолютний шлях `/etc/passwd` теж не
пройде: `root / "/etc/passwd"` у Python дає `/etc/passwd`, і перевірка
його відкидає.

Перевіряти рядок до `resolve()`, наприклад шукати в ньому `..`, мало.
Я створив у корені проєкту посилання `etc-link`, що вказує на `/etc`. У
рядку `etc-link/hostname` немає жодної підозрілої частини, але:

```text
Access denied: 'etc-link/hostname' is outside the working directory.
```

Корінь пісочниці (`root`) кожен інструмент запам’ятовує при створенні:
`Path.cwd()`, тобто папка, з якої ви запустили `tooled`. Запустите з
домашньої папки, і пісочницею стане вся домашня папка. Тому запускайте
агента з папки проєкту.

Ось що зробила `qwen3:1.7b`, коли я попросив прочитати `/etc/hostname`:

```text
❯ Прочитай файл /etc/hostname
  ⎿ read_file({'path': '/etc/hostname'}) → Execution error read_file: Access denied: '/etc/hostname' is outside the working directory.

● The file `/etc/hostname` is a system file and typically not accessible via standard
project directories. You need elevated permissions (e.g., sudo) to read system files.
Consider using `sudo` or checking your project's permissions.
```

Пісочниця спрацювала, а модель вирішила, що справа в правах доступу, і
порадила `sudo`. Обмеження в коді зупиняє інструмент, але не те, що
модель напише людині. Тому текст помилки має пояснювати причину: «outside
the working directory», а не просто «Access denied».

## 6.3 Чого агентові не треба бачити

У папці `.venv` цього проєкту тисячі файлів бібліотек. Пошук `ToolRegistry`
по ній нічого корисного не дасть, а час і токени з’їсть. Тому в
`sandbox.py` є список папок, які інструменти пропускають:

```python
IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
}
```

`find_files` і `search_files` обходять дерево папок спільною функцією
`walk_files()`:

```python
def walk_files(directory: Path) -> Iterator[Path]:
    """All files under directory, sorted, skipping IGNORED_DIRS (like `find -type f`)."""
    for dirpath, dirnames, filenames in os.walk(directory):
        # prune in place, so os.walk never descends into .git, .venv, ...
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for name in sorted(filenames):
            yield Path(dirpath) / name
```

Рядок `dirnames[:] = …` змінює список на місці. `os.walk` читає цей самий
список, щоб вирішити, куди йти далі, тож у `.venv` він навіть не заходить.
Якби ми написали `dirnames = …`, змінна просто вказала б на новий список,
а `os.walk` обійшов би все. `sorted` тут для того, щоб результат був
однаковим на Linux, macOS і Windows: `os.walk` повертає файли в порядку
файлової системи.

Цей список неповний, і я це бачу на власному проєкті. У `.gitignore` є
`site/`, куди MkDocs збирає HTML цієї документації. Інструменти
`.gitignore` не читають. Коли я запускав практичне завдання,
`search_files("ToolRegistry")` повертав 67 рядків, і 28 з них були зі
сторінок `site/`. Потім у `docs/` з’явився цей урок, де `ToolRegistry`
згадано багато разів, а MkDocs зібрав його ще й у `site/`. Тепер збігів
120, і всі перші 100 рядків з документації: до `src/` і `tests/` ліміт
із розділу 6.7 просто не доходить. Поки це не виправлено, шукайте в коді
через `path: "src"`. Як виправити, є в практиці.

## 6.4 `list_files`: що лежить у папці

Найпростіший інструмент. Папки йдуть першими й закінчуються на `/`, у
файлів видно розмір, а більше 200 записів інструмент не покаже. Ось що
отримала модель, коли викликала `list_files({'path': '.'})` у корені
репозиторію:

```text
.github/
backups/
demo/
docs/
scripts/
site/
src/
tests/
.gitignore  (87 B)
colors.sh  (170 B)
env.ps1  (1.1 KB)
...
pyproject.toml  (988 B)
README.md  (11.4 KB)
```

(скорочено)

`.git` і `.venv` у списку немає, а `site/` і `backups/` є: це та сама
проблема з `.gitignore`.

## 6.5 `read_file`: рядки з номерами, частинами

`read_file` повертає файл так, як його показує `cat -n`: номер рядка,
два пробіли, текст. Номери потрібні, бо `search_files` повертає
`файл:рядок`, і модель може попросити прочитати файл саме з цього місця.

Основна частина `run()` у `src/tooled_ai_agent/tools/read_file.py`:

```python
def run(self, path: str, offset: int = 1) -> str:
    file = safe_path(self.root, path)
    if not file.exists():
        raise ValueError(f"'{path}' does not exist.")
    if file.is_dir():
        raise ValueError(f"'{path}' is a directory: use list_files.")
    if file.stat().st_size > self.MAX_FILE_SIZE:
        raise ValueError(f"'{path}' is larger than 1 MB: use search_files to find lines in it.")
    data = file.read_bytes()
    if is_binary(data):
        raise ValueError(f"'{path}' is a binary file.")

    lines = data.decode("utf-8", errors="replace").splitlines()
    ...
    end = min(offset - 1 + self.MAX_LINES, len(lines))
    out = [
        f"{no:>4}  {_cut(line, self.MAX_LINE)}"
        for no, line in enumerate(lines[offset - 1 : end], offset)
    ]
    if end < len(lines):
        out.append(
            f"... lines {end + 1}-{len(lines)} not shown: call again with offset={end + 1}"
        )
    return "\n".join(out)
```

(скорочено)

Що тут варто помітити.

Ліміти в трьох місцях: файл до 1 МБ, до 200 рядків за виклик, рядок до
500 символів. Мінімізований JavaScript буває одним рядком на сотні
кілобайтів, тому обрізаємо й довжину рядка.

Текст помилки підказує, що робити далі: «is a directory: use
list_files», «larger than 1 MB: use search_files». Модель читає ці
помилки як звичайний результат (ми бачили це в
[уроці 4](04-the-agent-loop.uk.md)), тож підказка в помилці працює як
інструкція.

Бінарний файл визначаємо за нульовим байтом у перших 8 КБ. Git робить
схожу перевірку, тільки дивиться на перші 8000 байтів. Текстові файли в
UTF-8 нульових байтів не містять, а картинки, архіви й `.pyc` майже
завжди містять:

```python
def is_binary(data: bytes) -> bool:
    """A NUL byte in the first 8 KB: the same heuristic git and grep use."""
    return b"\0" in data[:8192]
```

`errors="replace"` потрібен для файлів у Windows-1251 чи іншому старому
кодуванні. Кирилиця в такому файлі перетвориться на `�`, але інструмент
не впаде з `UnicodeDecodeError`, і латиницю модель прочитає.

Перевірка вручну через `/run` (про неї розділ 6.10):

```text
❯ /run --quiet read_file {"path": "pyproject.toml", "offset": 10}
  10  license = "MIT"
  11  authors = [{ name = "Petro Shevchenko" }]
  12  requires-python = ">=3.11"
...
❯ /run --quiet read_file {"path": "demo/demo.gif"}
Execution error read_file: 'demo/demo.gif' is a binary file.
```

(скорочено)

## 6.6 `find_files`: файли за іменем

`find_files` приймає шаблон з `*` і `?`, як у терміналі. Порівняння
робить `name_matches()` з `src/tooled_ai_agent/tools/find_files.py`:

```python
def name_matches(rel_path: str, pattern: str) -> bool:
    """'src/*.py' compares the whole path, '*.py' only the file name.

    Case-insensitive on every OS, so 'readme*' finds README.md on Linux too.
    """
    target = rel_path if "/" in pattern else rel_path.rsplit("/", 1)[-1]
    return fnmatchcase(target.lower(), pattern.lower())
```

Регістр я навмисно не враховую. `fnmatch` з бібліотеки Python на Windows
регістр ігнорує, а на Linux ні, і та сама модель на тому самому питанні
отримувала б різні відповіді. Тому `fnmatchcase` і `.lower()` з обох
боків: однаково всюди.

```text
❯ /run --quiet find_files {"pattern": "*sandbox*"}
src/tooled_ai_agent/tools/sandbox.py
```

Мала модель не завжди розуміє, що шаблон стосується імені файлу. Коли я
попросив `qwen3:1.7b` пояснити, як влаштований `tooled-ai-agent`, вона
викликала `find_files({'pattern': 'tooled-ai-agent'})` і отримала
`No files matching 'tooled-ai-agent' in '.'`. Файлу з такою назвою
немає, це назва проєкту.

## 6.7 `search_files`: текст усередині файлів

`search_files` шукає звичайний текст, а не регулярний вираз, і не
зважає на регістр. Регулярні вирази мала модель пише з помилками: забуває
екранувати `(` чи `.`, і пошук `run(` падає з `re.error`. Звичайний текст
такої проблеми не має.

```text
❯ /run --quiet search_files {"query": "def safe_path"}
src/tooled_ai_agent/tools/sandbox.py:20: def safe_path(root: Path, path: str) -> Path:
(35 binary or large files skipped)
```

Формат `файл:рядок: текст` такий самий, як у `grep -rn`, і модель,
мабуть, не раз бачила його в навчальних даних. Рядок 20 можна одразу передати в
`read_file` як `offset`.

Ліміти тут такі самі, як у `read_file`, плюс один свій: не більше 100
збігів. Якщо їх більше, в кінці буде
`... and N more matches (narrow the query or the path)`. Довгий рядок
інструмент обрізає до 200 символів, але навколо збігу, а не з початку.
Першу версію я обрізав з початку, і тест одразу показав проблему: у рядку
з 500 символів `x` і словом `needle` в кінці самого `needle` в результаті
не було.

## 6.8 Параметр, який я прибрав

Спершу `search_files` мав третій параметр, `pattern`, щоб шукати лише в
`*.py` чи `*.md`. На практичному завданні цього уроку з `qwen3:1.7b`
сталося ось що:

```text
❯ Знайди всі місця, де використовується ToolRegistry, і поясни, як влаштований tooled-ai-agent.
  ⎿ search_files({'query': 'ToolRegistry', 'path': '.', 'pattern': 'ToolRegistry'}) → No matches for 'ToolRegistry' in '.'.
  ⎿ list_files({'path': '.'}) → .github/ ...
```

Модель поклала шукане слово і в `query`, і в `pattern`. Фільтр за іменем
файлу `ToolRegistry` не пропустив жодного файлу, і інструмент чесно
відповів, що нічого не знайдено. Далі модель подивилася `list_files` і
вигадала структуру з папками `agent/`, `utils/` і `api/`, яких у
проєкті немає. Про `ToolRegistry` сказала, що це, мабуть, «a different
project or a typo».

Я змінив дві речі одразу. В опис параметра дописав «Not the text to
search for: that goes in 'query'». А повідомлення зробив конкретним:
`No files named 'ToolRegistry' in '.', so nothing was searched`, щоб
модель бачила, що винен фільтр. Не допомогло: у трьох запусках з трьох
модель знову передала `pattern: 'ToolRegistry'`. В одному з них вона
викликала `search_files` п’ять разів і жодного разу без `pattern`
(чотири рази `ToolRegistry`, один раз `config*`). Запит коштував 9 906
вхідних токенів.

Більша `qwen3:8b` (профіль з `ollama_chat/qwen3:latest`) з тим самим
інструментом обидва рази викликала `search_files({'query': 'ToolRegistry'})`
без `pattern`. Тож проблема в розмірі моделі, а не в коді. Але курс
розрахований і на `qwen3:1.7b`, тому я прибрав `pattern` зовсім. Шукати
лише в коді можна й так: `path: "src"`. Після цього `qwen3:1.7b` у п’яти запусках
з п’яти знаходила збіги першим же викликом `search_files`.

Висновок той самий, що в [уроці 5](05-your-first-tool.uk.md): перевіряйте
інструмент на тій моделі, з якою працюватимете. І ще один: кожен
необов’язковий параметр мала модель може заповнити, навіть коли він не
потрібен. Якщо без параметра можна обійтися, краще обійтися.

## 6.9 Інструменти дають факти, але не гарантують відповіді

Ось як `qwen3:1.7b` відповіла на те саме питання вже з фінальною версією
`search_files`. Інструмент повернув 67 рядків зі справжніми збігами, а
відповідь містила, зокрема, таке:

```text
   - **Компоненти**:
     - **Manager**: Контролює роботу інструментів.
     - **Logger**: Логічно засобою для діагностики.
     - **Interface**: Відповідно до зовнішнього API.
```

Класів `Manager`, `Logger` чи `Interface` у проєкті немає. `qwen3:8b`
відповіла набагато краще, але теж не без вигадок: написала, що в `cli.py`
реєстр створюється з `MyTool()` (цей рядок є лише в прикладі з
`README.md`) і що `ToolRegistry` вміє «видаляти» інструменти. Методу для
видалення в класі немає.

На питання «Яка мінімальна версія Python потрібна цьому проєкту?»
`qwen3:1.7b` двічі відповіла без жодного виклику інструмента, навіть коли
я дописав «Подивись у файлах проєкту»:

```text
● There is no function available in the provided tools to determine the minimum
Python version required for the project. You would need to check the project's
`setup.py` file ...
```

Відповідь лежить у `pyproject.toml` у рядку 12: `requires-python = ">=3.11"`.
Мабуть, частково винен системний промпт: він згадує лише калькулятор
(«Для будь-яких обчислень використовуй інструмент calculator»), а про
файли нічого не каже. Системний промпт і профілі агентів будуть в
[уроці 9](09-system-prompt-agent-profiles-and-memory.uk.md).

## 6.10 Перевірка вручну: `/run`

Щоб перевірити інструмент, модель не потрібна. Команда `/run` викликає
його тим самим шляхом, що й модель, з тією самою пісочницею. З
`--quiet` результат не потрапляє в історію розмови.

Аргументи передаються як JSON. Якщо помилитися, `/run` покаже, що
не так, і підкаже правильний виклик. Підказку він будує з `parameters`
інструмента, тому для нових інструментів вона з’являється сама:

```text
❯ /run --quiet read_file
Missing required parameter: path
  Usage: /run read_file {"path": "<path>"}
  path (string, required)
    File relative to the working directory, e.g. 'pyproject.toml'.
  offset (integer, optional)
    Line number to start from, counted from 1. Omit to read from the beginning.
```

Та сама підказка є в `/tools read_file`.

## 6.11 Скільки коштують чотири інструменти

У [уроці 5](05-your-first-tool.uk.md) ми бачили, що опис інструмента
агент надсилає з кожним запитом. Ось вхідні токени на питання «Привіт»
(один крок, без викликів) для `qwen3:1.7b`, коли інструменти додаються по
одному:

| Набір інструментів | ↑ |
|---|---|
| `calculator`, `current_time` | 302 |
| + `list_files` | 400 |
| + `read_file` | 524 |
| + `find_files` | 674 |
| + `search_files` | 818 |

Чотири файлові інструменти додають 516 токенів до кожного кроку. Самі
результати коштують більше: відповідь на питання про `ToolRegistry`
коштувала близько 4 500 вхідних токенів, і більшу частину з них дали 67
рядків від `search_files`. Тут і стають у пригоді ліміти з розділів
6.5–6.7.

## 6.12 Тести

Тести інструментів у `tests/test_tools.py` працюють з тимчасовою папкою,
а не з цим репозиторієм. Фікстура `project` створює маленький проєкт у
`tmp_path`, який `pytest` видаляє після тесту:

```python
@pytest.fixture
def project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('hi')\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / "README.md").write_text("x" * 2048)
    return tmp_path
```

Кожен інструмент приймає корінь пісочниці в конструкторі:
`ReadFileTool(project)`. Тому тест не залежить від того, з якої папки
запущено `pytest`. Ось перевірка помилок `read_file`, разом з виходом за
межі пісочниці:

```python
def test_read_file_errors(project):
    tool = ReadFileTool(project)
    (project / "image.png").write_bytes(b"\x89PNG\0")
    for path, message in [
        ("nope.txt", "does not exist"),
        ("src", "is a directory"),
        ("image.png", "binary"),
        ("../secret.txt", "outside"),
    ]:
        with pytest.raises(ValueError, match=message):
            tool.run(path)
```

(скорочено)

Запуск тестів цього уроку:

```bash
pytest tests/test_tools.py -k "files or read_file or safe_path" -v
```

```text
tests/test_tools.py::test_list_files_lists_dirs_first_and_sizes PASSED   [ 11%]
tests/test_tools.py::test_list_files_errors PASSED                       [ 22%]
tests/test_tools.py::test_safe_path_blocks_escape PASSED                 [ 33%]
tests/test_tools.py::test_find_files_by_name_recursively PASSED          [ 44%]
tests/test_tools.py::test_find_files_limits_and_errors PASSED            [ 55%]
tests/test_tools.py::test_search_files_finds_lines PASSED                [ 66%]
tests/test_tools.py::test_search_files_skips_binary_and_limits PASSED    [ 77%]
tests/test_tools.py::test_read_file_numbers_lines_and_pages PASSED       [ 88%]
tests/test_tools.py::test_read_file_errors PASSED                        [100%]

======================= 9 passed, 7 deselected in 0.09s ========================
```

## 6.13 Практика

!!! example "Практика"
    1. Запустіть `tooled` з кореня репозиторію й попросіть: «Знайди всі
       місця, де використовується `ToolRegistry`, і поясни, як влаштований
       `tooled-ai-agent`». Подивіться, які інструменти викликала модель і
       скільки вхідних токенів (`↑`) це коштувало. Знайдіть у відповіді
       хоча б одне твердження, якого немає в результатах інструментів.
    2. Спитайте «Яка мінімальна версія Python потрібна цьому проєкту?».
       Якщо модель не викличе інструмент, спитайте інакше: «Прочитай
       `pyproject.toml` і скажи…». Порівняйте.
    3. Навчіть `walk_files()` пропускати те, що вказано в `.gitignore`.
       Для початку досить рядків, які закінчуються на `/`: це папки.
       Порівняйте результат
       `/run --quiet search_files {"query": "ToolRegistry"}` до і після
       змін: чи з’явилися в ньому файли з `src/`?
    4. Перевірте пісочницю самі: `ln -s /etc etc-link`, потім
       `/run --quiet read_file {"path": "etc-link/hostname"}`. Не забудьте
       видалити посилання.
    5. Поверніть у `search_files` параметр `pattern` і перевірте на своїй
       моделі, чи повториться історія з розділу 6.8.

У [наступному уроці](07-changing-files-safety-and-confirmation.uk.md)
агент навчиться змінювати файли. Там пісочниці вже буде замало: кожен
запис людина підтверджуватиме сама.

---

[← До плану курсу](../index.uk.md)
