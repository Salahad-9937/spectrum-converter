# Архитектура проекта

## Цель

Один вычислительный движок с независимыми интерфейсами. CLI нужен для разработки, пакетной работы и автоматизации. Будущий Flutter GUI будет вызывать собранный engine-процесс, а не импортировать Python-модули и не запускать исходники репозитория.

```text
CLI -------------------+
                       |
Flutter GUI -> Engine -+--> Application/Core API --> Format handlers
                       |                              |-- .sp  (2D)
                       |                              |-- .sp3 (самостоятельная 3D-сцена, исследование)
                       |                              |-- Origin 2D postprocessing
                       |                              `-- Origin 3D assembly из нумерованных .sp-срезов
                       +--> JSON / NDJSON contract
```

## Слои

### `core`

Не знает о терминале, Flutter, окнах, путях установки приложения или способе распространения.

- `models.py` — модели плана, результата и отчёта.
- `discovery.py` — поиск и классификация входных файлов.
- `runner.py` — планирование и выполнение задач.
- `formats/sp2d.py` — исключительно обработчик 2D `.sp`.
- `formats/sp3d.py` — отдельный модуль исследования 3D `.sp3`.
- `formats/origin.py` — статистическая сборка серий 2D-спектров в Origin-книги.
- `formats/origin_3d.py` — сборка 3D-таблиц X/Y/Z из нумерованных текстовых представлений `.sp`-срезов.

Нельзя помещать код Flutter, CLI-форматирование, системные диалоги или платформенную упаковку в `core`.

### `cli`

`cli.py` — адаптер аргументов командной строки к функциям core. CLI не реализует алгоритмы обработки. Отсутствие аргументов показывает справку; запуск UI не является скрытым поведением команды.

### Будущий Flutter

Flutter не должен зависеть от Python-исходников или установленного Python на машине пользователя. CI создаёт платформенный engine-бинарник. Flutter-приложение включает подходящий бинарник в свои ресурсы, извлекает его в доступное для исполнения место (если этого требует ОС) и запускает через `Process.start`.

Для операций используется `--events`. Flutter читает stdout построчно как NDJSON, показывает прогресс и обрабатывает финальное событие `report`. stderr предназначен для диагностических сообщений. Exit code остаётся окончательным признаком успеха/ошибки процесса.

Не следует делать один универсальный portable-бинарник для всех ОС: engine собирается отдельно для каждой целевой ОС и архитектуры. Flutter-пакет включает только соответствующий артефакт.

## Правила расширения форматов

Каждый бинарный формат получает собственный модуль и собственный набор тестовых образцов. Обработчик `.sp3` не должен наследовать смещения, сигнатуры или типы полей `.sp` без подтверждения экспериментальными данными. Общими могут быть только нейтральные инфраструктурные модели и механизмы запуска.

## Сохранение прежних алгоритмов

В этой итерации обработчик `.sp` перенесён в отдельный пакетный модуль без замены его метода чтения бинарной структуры. Исправлены только две локальные ошибки нормализации результата: разбор даты в AM/PM-виде и несогласованное имя поля `Cycle Time [ms]`. Алгоритм Origin перенесён отдельно; разбор строк теперь выдаёт диагностическую ошибку с номером строки вместо необъяснимого `IndexError` при некорректной строке.

## Рабочие потоки OriginLab

Постобработка 2D и 3D разделена и запускается явно. `convert` в режиме `auto` занимается только `.sp`; `convert --mode origin` формирует `BookN.txt` с длиной волны, средним, стандартным отклонением и отдельными столбцами измерений. `assemble-3d` формирует `3D_Group_N.txt` с координатами X/Y/Z из выбранных текстовых представлений нумерованных срезов. Обе операции группируют файлы по префиксу до `#` в пределах одного каталога. Автоматически определять назначение группы по имени нельзя: одинаковый шаблон имён используется и для серий 2D-измерений, и для 3D-срезов.

`.sp3` не используется как контейнер для поиска или проверки срезов. Это самостоятельный файл полной сцены; `.sp`-срезы являются отдельными файлами и могут дублировать данные сцены. Алгоритм 3D-сборки работает по самим выбранным `.sp`-срезам/их TXT-экспортам, а не по `.sp3`.

Подробный `*_metadata_details.txt` — исследовательский артефакт и по умолчанию не создаётся. Его генерация включается параметром `--write-details`.

## Flutter GUI

The optional desktop GUI lives in `flutter_ui/` and is a client of the standalone Engine process. It presents one shared measurement workspace rather than separate conversion screens. Source files and directories are selected once and reused by discovery, `.sp` conversion, and subsequent OriginLab post-processing. After conversion, the GUI rescans the original locations and configured output directory so generated TXT groups become available without reselection.

Each detected Origin group can be assigned to OriginLab 2D, OriginLab 3D, or left untouched. Assigned groups are batched by operation type before invoking the Engine. Batching is important: it preserves the Engine's sequential `BookN.txt` / `3D_Group_N.txt` naming across multiple groups and prevents each separately launched group from overwriting `Book1.txt` or `3D_Group_1.txt`.

Flutter does not parse scientific source files or reproduce Core algorithms. It invokes the platform-matched standalone Engine, consumes NDJSON for streaming `.sp` conversion, and consumes JSON reports for OriginLab operations. The activity log is shared and remains visible across the entire workspace. The `.sp3` binary inspector and detailed binary-research metadata generation remain developer-only CLI capabilities and are intentionally absent from the GUI.
