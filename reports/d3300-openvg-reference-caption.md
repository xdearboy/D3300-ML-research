# D3300: реальная хостовая отрисовка через EGL/OpenVG

Исполняется [официальный Khronos OpenVG 1.1 Reference Implementation](https://github.com/KhronosGroup/OpenVG-Registry/blob/d5a97741751414ebe6cae4e435ebd5fe03e2bf10/ri/openvg-1.1-ri.zip), со штатным безоконным backend `null`. Источник закреплён по SHA-256 `790cc43a5c8566e83b854caafd6a5435f9be73cdfc0503a66674b5c8c2e82594`. Сборка берёт только разрешительно лицензированную реализацию EGL/OpenVG и заголовки; поставляемые Windows-бинарники и пример Tiger не извлекаются и не используются. К исполняемому файлу копируется исходное уведомление о лицензии; сохраняйте его при распространении. Локальная адаптация нужна для 64-битного хоста: RI хранит указатель в `VGHandle`, поэтому только тип дескриптора расширен до `uintptr_t`. Формат пикселей остаётся RGBA8.

Скачайте архив по ссылке выше; нужны Python 3 и C++11:

```bash
python3 tools/build_d3300_openvg_ri.py /path/to/openvg-1.1-ri.zip build/d3300_openvg_ri
build/d3300_openvg_ri > caption.ppm
build/d3300_openvg_ri --blank > blank.ppm
```

Программа вызывает `vgCreateImage`, `eglCreatePbufferFromClientBuffer(EGL_OPENVG_IMAGE)`, `eglMakeCurrent`, затем очищает поверхность и рисует контуры своего шрифта через `vgAppendPathData`, paint и `vgDrawPath`. После `vgFinish` последовательно читает поверхность через `vgReadPixels` и, после отсоединения, исходный VGImage через `vgGetImageSubData`. Оба массива должны совпасть по всем 76 800 RGBA-байтам; покрытие сверяется с координатами заданных фигур. В режиме `--blank` тот же путь работает без рисования контуров.

В проверенном Linux x86-64 запуске Khronos RI сообщает EGL 1.2; создан одновыборочный pbuffer 480×40. С подписью получили 1 584 отличающихся от фона пикселя; в blank-контроле 0. PPM записывается только после всех проверок.

Это **тест OpenVG/EGL API**. Размер 480×40 взят из [опубликованной записи подготовки предупреждения Nikon](https://github.com/xdearboy/D3300-ML-research/blob/c1fb5ec7c2238beb3f617e271bb1ca9f22a15ca4/reports/pbuffer-blocker.md), а подпись D3VO.RU и формы глифов заданы в демо. Это не воспроизведение нативного шрифта, 4× MSAA-конфигурации или захваченного вывода камеры: открытой полной API-трассы с геометрией подписи и образцом результата нет. Программа не интерпретирует слова команд GV330 и не подтверждает GPU, IRQ, старт камеры, вывод на LCD или совместимость с прошивкой.

## Проверка записанной части EGL

```bash
build/d3300_openvg_ri --egl-trace
```

Этот режим **не рисует подпись**. Он переносит только явно известные параметры [записи pbuffer](https://github.com/xdearboy/D3300-ML-research/blob/c1fb5ec7c2238beb3f617e271bb1ca9f22a15ca4/reports/verified-pbuffer-blocker.json) и её [исходного вызова](https://github.com/xdearboy/D3300-ML-research/blob/c1fb5ec7c2238beb3f617e271bb1ca9f22a15ca4/tools/probe_pbuffer_native.py#L68-L91):
OpenVG API, выбранные `EGL_SAMPLE_BUFFERS=1` и `EGL_SAMPLES=4`, `EGL_OPENVG_IMAGE`, пустой список атрибутов pbuffer, образ 480×40. Полный список из 17 слов для `eglChooseConfig` в текстовой трассе не выгружен. Мы просим совместимый RGBA8-конфиг на RI по известным ограничениям, но не восстанавливаем остальные атрибуты и не переносим ID 23. Нулевой образ и незарегистрированный конфиг должны вернуть `EGL_BAD_PARAMETER (0x300C)` и `EGL_BAD_CONFIG (0x3005)`; для второго контроля в RI используем нулевой handle конфига, а не адрес из Nikon.

Выбор 4× в конфиге и реальный 4×-образ — разные вещи. У RI вызов `eglCreatePbufferFromClientBuffer` идёт через `Drawable(Image*, …)`, а `Surface(Image*)` в архивном исходнике явно устанавливает `m_numSamples(1)`. У Nikon записан вход в ветку выделения multisample-буфера, но отсутствуют возврат pbuffer и его установка текущим. Поэтому последующие `eglMakeCurrent` и оба чтения подтверждают только **продолжение на RI**. Для проверки чтения используем не кадр камеры, а [охранный байт 0xA5 из опубликованного стенда](https://github.com/xdearboy/D3300-ML-research/blob/c1fb5ec7c2238beb3f617e271bb1ca9f22a15ca4/tools/d3300_unicorn_info_lens_draw.py#L236): он заполняет RI-образ до привязки и должен сохраниться во всех 76 800 байтах обоих чтений.

Проверенный вывод RI: EGL 1.2, конфиг 11, `1/4`, обе ошибки совпали, `guard_readback_bytes_matched=76800`. Оба прежних PPM после пересборки совпали побайтно.

Из [записи глифов](https://github.com/xdearboy/D3300-ML-research/blob/c1fb5ec7c2238beb3f617e271bb1ca9f22a15ca4/reports/d3300-c102-glyph-vertices.md) не получается API-replay текста: она даёт selector, origin/advance одного глифа и отдельно нативные слова геометрии, но не полный список команд и координат `vgAppendPathData`, привязки путей ко всем глифам, состояние `vgSetPaint`/матриц для непрерывного рисования и контрольный readback. Нативные слова, контуры исходного шрифта и пиксели камеры не используются.
