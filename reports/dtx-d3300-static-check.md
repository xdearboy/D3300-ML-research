# Dtx на D3300 C 1.02: проверка старого декодера

Собран и запущен именно Dtx из [NikonHacker 89ad735](https://github.com/simeonpilgrim/nikon-firmware-tools/tree/89ad7354b6d721260b3e999061fefc51f3580ee0/Java/Emulator).
На Linux использован OpenJDK 21.0.13.1 и Java 8 как уровень исходника/байткода.
Исходники декодера не правились. Отдельно сгенерирован файл метаданных
`ApplicationInfo.java` из штатного шаблона Ant. Декодирование проходило
без GUI, с отдельным рабочим каталогом и без запуска эмулятора.

Возраст подтвердился: [файл Dtx последний раз менялся в 2014](https://github.com/simeonpilgrim/nikon-firmware-tools/commit/5cd1752e284591e1d89911722d15b07be92d6b50), а
[таблица инструкций — в 2016](https://github.com/simeonpilgrim/nikon-firmware-tools/commit/0e7fe119b18437af6ea92eb10a4c6c494aaf43df).
Активность в других частях репозитория не означает, что эти файлы обновлялись.

## Что совпало

Проверен декодированный A с SHA-256 `686b727ecc0ec7296772f3cdb0cee48086c60836ea2073e9f6e17e755c36c807`.
В [карте Dtx](../tools/fixtures/dtx-d3300-a-windows.txt) заданы пять
локальных окон с известной шириной инструкций, без заимствования карты D5100.
Сопоставление вывода Dtx с нашим разбором дало:

- **11/11 пар BEXT/BINS:** все восемь битов первого байта и три проверенные
  записи во второй байт пакета 0x11. Совпали регистры, смещения и номера битов.
- **7/7 контрольных инструкций:** ветка начального MIPS32 по `0xBFC0050C`,
  TX LUI и LW по `0xBFC11232/36`, чтение снимка и два сброса флагов
  по `0xBFC4303A/42/44`, запись байта в HSIO0 по `0xBFC5011A`.
  Dtx трактует `F7D7 4BEA` как LUI, а не ADDIU.

Это проверка декодирования по указанным адресам, а не сертификат других функций,
автоматического определения границ или совместимости на macOS. Наш разбор
создавался с опорой на таблицу NikonHacker, поэтому совпадение проверяет
независимость реализации, но не два независимых источника спецификации.

## Как повторить со своим JDK

Нужны локальный клон NikonHacker на указанном коммите и декодированный A.
Ниже используется оболочка bash; сборка не меняет клон. В `dtx_root`
укажите абсолютный путь к каталогу `Java/Emulator` в клоне NikonHacker,
в `project` и `image` — абсолютные пути к этому репозиторию и образу A.

```bash
scratch=$(mktemp -d)
mkdir -p "$scratch/classes" "$scratch/home" "$scratch/gen/com/nikonhacker"
sed -e 's/@APPNAME@/NikonEmulator/g' -e 's/@APPVERSION@/2.54/g' \
    -e 's/@BUILDTIME@/local-static-check/g' \
    "$dtx_root/src/template/com/nikonhacker/ApplicationInfo.java" \
    > "$scratch/gen/com/nikonhacker/ApplicationInfo.java"
jars=$(printf '%s:' "$dtx_root"/lib/*.jar)
jars=${jars%:}
java -m jdk.compiler/com.sun.tools.javac.Main -encoding UTF-8 -source 8 -target 8 \
    -proc:none -cp "$jars" -sourcepath "$dtx_root/src/main:$scratch/gen" \
    -d "$scratch/classes" "$dtx_root/src/main/com/nikonhacker/disassembly/tx/Dtx.java"
(
    cd "$scratch" || exit
    java -Xmx512m -Djava.awt.headless=true -Duser.home="$scratch/home" \
        -cp "$scratch/classes:$jars" com.nikonhacker.disassembly.tx.Dtx \
        -waddress -whexcode -x "$project/tools/fixtures/dtx-d3300-a-windows.txt" \
        -o verify.asm "$image"
)
grep -E '^BFC11232|^BFC3A1AE|^BFC3A1B2|^BFC5011A' "$scratch/verify.asm"
```

Dtx может напечатать ошибку, не вернув ненулевой exit code. Поэтому проверять
нужно содержимое `verify.asm` и отсутствие ошибки, не только код возврата.
В прогоне не загружались XML-настройки, сторонние проекты или прошивки других
камер. Старые библиотеки и эмулятор не нужны как постоянно работающая часть
проекта: Dtx достаточно использовать как локальный инструмент сверки,
а нашим тестам оставить минимальный декодер.
