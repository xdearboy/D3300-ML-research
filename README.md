# D3300-ML Research — Nikon D3300 C 1.02

Исследовательский проект по статическому анализу компонентов A и B Nikon D3300 C 1.02 и прототипированию архитектуры расширений в хостовом симуляторе.

> Важно: репозиторий не содержит устанавливаемую прошивку или проверенный загрузчик ARM-кода. Ничего из `payload/`, `core/dml_draw_buffer.*`, `core/dml_camera_status_hw.*` и `modules/` нельзя считать готовым для запуска на камере.

## Подтверждённые результаты

- Декодирование контейнера C 1.02 и воспроизводимые хеши извлечённых компонентов.
- [Стартовый код A](reports/verified-a-firmware-architecture.md) содержит MIPS32 big-endian и переход в MIPS16 за пределами первых 64 КиБ. Назначение периферии требует отдельной проверки.
- В A проверены [циклы инициализации](reports/a-startup.md) и [компактный селектор](reports/a-compact-selector.md). [Версия A](reports/ab-serial-and-version.md) прослежена до отправки по HSIO0, в B [KrDriver принимает команду №2](reports/b-kr-transport.md) и передаёт шесть байт объекту версии. По таблицам сошлись 66 из 69 длин при тех же ID и встречных направлениях. Это доказательство на уровне кода, не измерение линии на плате.
- В [тракте переключателей](reports/b-kr-switch-info.md) один бит состояния A прослежен через пакет 0x11 до логического события 0x0C в B. Подпись физической кнопки не установлена.
- В B разобраны [формирование записи кнопки](reports/b-input-source.md) и [назначение CINFOManager для данных экрана](reports/b-status-transport.md). Команда `python3 tools/d3300_info_bindings.py "$D3300_FIRMWARE"` выводит все 24 записи указателя из функции регистрации.
- ARM/Thumb ELF-инструменты, индекс поиска, Ghidra-скрипты и тестовые фикстуры.
- Идентификация объекта `CKRRCCameraStatus` по RAM `0x10491580`, vtable `0x9151F6F0` и RTTI. Подтверждено кольцо 8-байтных битовых снимков; байты объекта `+0x8C..+0x98` являются индикаторами переходов, а не прямыми параметрами съёмки. Семантика битов пока не установлена.
- Найден отдельный `CKRRCInfoDispData` по RAM `0x10492714`: 11-снимковое кольцо по 52 байта и декодер отображаемых состояний. Это текущий основной кандидат для восстановления штатных значений shutter/aperture/ISO.
- Статически прослеженные участки `RelayEventEx`, `COPNOQueueButton`, 16-байтной записи состояния кнопок и `CSYSCAppButtonController`. Привязка большинства числовых кодов к физическим кнопкам остаётся кандидатной.
- Таблица DrawBuffer по `0x104A0868`: 20 записей с шагом 20 байт и несколько наблюдаемых операций. Формат пикселей, точные поля записи и безопасный callback/hook не установлены.
- Признаки T-Kernel в B-firmware. Точные syscall ABI, task IDs и безопасная схема загрузки модуля ещё требуют проверки.

Подробные доказательства и границы выводов находятся в `reports/`. Адрес считается подтверждённым только при наличии воспроизводимого дизассемблирования или проверки ожидаемых байт.

## Хостовые прототипы

Следующие компоненты нужны для проектирования и тестирования интерфейсов, но не доказывают совместимость с камерой:

- меню и модель жизненного цикла `payload`;
- ARGB8888-рендерер и BMP/PPM-экспорт;
- экран параметров съёмки;
- focus peaking, zebra и histogram на синтетическом буфере;
- T-Kernel task/message-buffer simulator;
- экспериментальный генератор 700-байтных Picture Control файлов.

Совместимость генерируемых `.NOP/.NCP` с Nikon не подтверждена эталонными файлами или независимым парсером. Не импортируйте их в камеру.

## Сборка и тесты

```bash
make clean && make test
```

Это запускает хостовый симулятор, C unit-тесты и Python-тесты. Успешные тесты подтверждают поведение моделей, а не аппаратную совместимость.

Быстрая локальная проверка UI, если нет образов прошивки или недоступен CI:

```bash
make test-host-ui
```

To try the separate stock-style menu preview (no firmware files or camera
connection), run `make run-stock-menu`. Press `m a s d` to open the menu,
move to its tabs, select Setup, and enter its item list. A second `d` opens
Monitor brightness; `w/s` change the preview value, `e` confirms it and
`x` simulates a shutter half-press. Input may require Enter in a standard
terminal. Brightness exists only in this process. Other displayed items
are navigation examples, not implemented settings. The existing project
simulator and its key bindings are unchanged.

For viewfinder-style information, `r` (top INFO) shows or hides current
settings; on the INFO screen, `i` (rear i) opens Quick settings. Use `w/s`
to select ISO sensitivity or Exposure compensation, then `e` to open its
options. In options, `w/s` change the preview value, `e` saves it, and `i`
or `a` goes back without saving. `x` simulates a shutter half-press and
drops any unconfirmed edit. In this preview, `m` opens the regular menu
from Quick settings or its options without saving a draft. From a fresh
start, try `r i s e s e i` to
set +0.3 EV without touching ISO. These are local demo settings and
terminal bindings, not camera events or a Live View implementation.
See the [Nikon D3300 User's Manual, pp. 8–10](https://download.nikonimglib.com/archive2/6vPLA00z1MH502OwUWK14lIo8m81/D3300_SG%28En%2902.pdf#page=26)
and [Exposure Compensation, p. 74](https://download.nikonimglib.com/archive2/6vPLA00z1MH502OwUWK14lIo8m81/D3300_SG%28En%2902.pdf#page=92).


Это семь тестовых программ: клавиши, меню, рендеринг, экран информации, оверлеи и тестовые файлы Picture Control. Цель не собирает полный симулятор, не читает образы прошивки и не подключается к камере. Результат не подтверждает физические коды кнопок, обмен A↔B или импорт профилей на D3300.

Для проверки инструкций обоих компонентов укажите пути к локальным декодированным файлам.

```bash
D3300_A_FIRMWARE=/path/to/a860_010101.bin D3300_FIRMWARE=/path/to/b860_102.bin make test
```

Для [повторной проверки через Zword](reports/zword-ui-check.md) задайте `D3300_ZWORD` с путём к его CLI и `D3300_FIRMWARE` с путём к B. Временный ELF с локальными именами и хранилище анализа удаляются после теста.

Для быстрой проверки запустите `make audit-fast D3300_FIRMWARE=/path/to/b860_102.bin`. Одиннадцать анализаторов используют кэш по хешам образа и кода. Тесты событий и меню выполняются каждый раз. Переменные `D3300_A_FIRMWARE` и `D3300_ZWORD` добавляют соответствующие проверки. Полный вывод доступен через `python3 tools/d3300_fast_audit.py "$D3300_FIRMWARE" --verbose`, принудительный пересчёт через `--force`.

```bash
./build/d3300_sim --interactive
./build/d3300_sim --screenshot-info info_screen.bmp
./build/d3300_sim --screenshot-assist assist_preview.bmp
```

Это клавиши терминала, не коды кнопок Nikon: `a` / `d` переключают вкладки открытого меню, а `a` вне меню меняет виртуальную точку фокуса. Для выбора используется `e`, Enter игнорируется.

Для [трассировки штатного меню](reports/menu-event-state.md) достаточно хостового симулятора.
Аргументы `--trace-menu` задают код записи, два её слова и второе слово ответа на запрос 5 (S).

```bash
./build/d3300_sim --trace-menu 0x0B 1 0 0
./build/d3300_sim --trace-menu 0x0B 0 0 0
```

Для кода 0x0B обе записи дают ID 27. Первая приводит к слоту +0x44, вторая к +0x48.
Поле JSON `if_table_reached` показывает метод при условии, что экран дошёл до таблицы
и указатель в +0x28 ненулевой. `runtime_branch` отмечает зависимость от дополнительных
данных. Входные записи синтетические, физические кнопки по этим кодам пока не установлены.

[Поиск экранов](reports/menu-factory.md) охватывает 442 значения в фабрике штатного меню.
Колонка `manager_28` в [готовом индексе](reports/menu-views.csv) показывает условие выбора.

```bash
python3 tools/d3300_menu_factory.py "$D3300_FIRMWARE" --id 8
python3 tools/d3300_menu_factory.py "$D3300_FIRMWARE" --find PicCtrl
```

Посмотреть кривую Classic Chrome отдельно от симулятора можно командой
`make demo-film-curve`. Откройте `build/classic-chrome-curve.svg` в браузере:
сверху линейная шкала серого, снизу та же шкала после LUT проекта. Это
синтетическая проверка яркости, не цветовой профиль камеры и не её вывод.

Для сравнения на своей фотографии экспортируйте RAW как 8-битный RGB JPEG
или PNG (лучше sRGB), затем запустите:

```bash
python3 -m venv build/film-preview-venv
build/film-preview-venv/bin/python -m pip install 'Pillow>=10.1'
make demo-film-curve
build/film-preview-venv/bin/python tools/d3300_film_preview.py ~/Pictures/photo.jpg -o build/photo-preview
```

В новом каталоге `before-after.png` содержит сравнение, `after.png` —
результат в полном разрешении после учёта ориентации EXIF. Исходник не
меняется, существующий каталог не перезаписывается. Для синтетической
шкалы вместо пути задайте `--demo`. Проверки: `PATH="$PWD/build/film-preview-venv/bin:$PATH" make test-film-preview`.

Инструмент работает локально, приводит встроенный ICC к sRGB (без профиля
предполагает sRGB) и применяет ту же 8-битную LUT к R, G и B. Это только
тоновой эксперимент: не эмуляция Fujifilm, не результат Nikon Picture
Control, не конвертер NEF. Выходные PNG не содержат EXIF/GPS исходника.

Экспорт Picture Control предназначен только для записи в тестовый каталог:

```bash
./build/d3300_sim --export-fuji-profiles /tmp/d3300-profile-fixtures
```

## Проверка своего текста на хосте

Нужен локальный декодированный компонент B именно от C 1.02, а не файл обновления целиком. Команды проверены с Python 3.12 и привязками Unicorn 2.1.4. Для отрисовки укажите в `LIBUNICORN_PATH` каталог [сборки библиотеки с исправлением Thumb](reports/d3300-c102-hif-raster.md#run).

```bash
export D3300_B_FIRMWARE=/path/to/b860_102.bin
export LIBUNICORN_PATH=/path/to/local/unicorn-arm-build
python3 -B tools/d3300_unicorn_hif_custom.py "$D3300_B_FIRMWARE" "DEVO / D3VO.RU"
D3300_VERIFY_HIF_FULL=1 python3 -B -m unittest discover -s tests -p test_b_hif_custom.py -v
```

Первая команда печатает JSON, не сохраняя изображение. Для примера ожидаются `placed_units: 14`, `draws: 12` и `nonzero_pixels: 2897`. Допустимы 1–24 символа: заглавные латинские буквы, цифры, пробел, точка, косая черта и дефис. Строка должна содержать видимый символ и помещаться в 416 пикселей. Во второй команде должны пройти все пять тестов без пропусков.

Эталон использует штатный код шрифта в программном буфере типа 3. Штатный INFO использует тип 5. Проверка не подтверждает показ на LCD при включении и не измеряет длительность.

### Односекундная строка внизу INFO

[Хостовый прогон](reports/d3300-c102-info-strip.md) меняет текст одного штатного виджета. На отметке 999 мс остаётся свой текст, на 1000 мс возвращается текущее предупреждение или строка скрывается. Время отсчитывает хост от первого принятого события INFO, а не от включения камеры. Начните строку с видимого символа.

```bash
python3 -B tools/d3300_unicorn_info_strip.py "$D3300_B_FIRMWARE" "DEVO / D3VO.RU"
python3 -B tools/d3300_unicorn_info_strip.py "$D3300_B_FIRMWARE" "D3VO" --restore blank
python3 -B -m unittest -v tests.test_b_info_strip
```

Для непустых строк проверяются все позиции символов и вход первого глифа в OpenVG типа 5. Вывод на LCD и реальный запуск камеры здесь не моделируются.

[Разбор первого обновления INFO](reports/d3300-c102-info-first-refresh.md) показывает, почему подтверждение LCD запуска не задаёт таймер. Прогон: `python3 -B tools/d3300_unicorn_info_first_refresh.py "$D3300_B_FIRMWARE"`.

## Правила исследования

- не создавать устанавливаемую прошивку и не выполнять операции с камерой;
- не объявлять адрес, ABI, формат или код кнопки подтверждённым без дизассемблирования;
- отделять наблюдаемый факт, гипотезу и хостовую модель;
- поддерживать `make test` и делать отдельные Git-коммиты;
- не включать оригинальные firmware blobs в Git.

Текущий безопасный следующий шаг — восстановить реальные структуры сообщений и DrawBuffer по потребителям/производителям, после чего обновлять модели только на основании найденных инструкций.
