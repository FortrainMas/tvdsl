# Hohotunchik

Hohotunchik — компилятор Funny для JVM на Python. CLI показывает токены, AST и промежуточный код, собирает `.class` и запускает выбранную функцию.

## Запуск

Команды выполняются из папки `tvdsl_project`. Для CLI нужны `uv` и Python 3.12+. Для JVM-команд и тестов нужен JDK 11+ в `PATH` или `JAVA_HOME`.

```sh
uv run hohotunchik lex examples/good_precedence.funny
uv run hohotunchik parse examples/good_precedence.funny
uv run hohotunchik check examples/good_precedence.funny
uv run hohotunchik ir examples/good_while_basic.funny
uv run hohotunchik run examples/good_recursion_fact.funny fact 5
# 120
```

Команда `compile` записывает `.class` в папку, указанную через `-o`. Имя класса задаёт `--class-name`. Команда `run` собирает класс во временной папке и передаёт имя функции и аргументы Java-программе `Runner`. Числа передаются как `5`, массивы как `'[9, 1, 4]'`. Флаг `--no-opt` у обеих команд отключает оптимизации IR. [Исходник Runner](src/hohotunchik/jvm/Runner.java)

`parse` показывает AST до проверки типов, `check` добавляет типы и выводит ошибки с позициями. `ir` выводит JSON с кодом до и после оптимизаций, CFG, живостью и раскраской. Текстовый вариант доступен через `uv run ir-builder examples/good_while_basic.funny`.

## Как устроен компилятор

1. [Лексер](src/hohotunchik/lexer/lexer.py) читает исходник по минимизированному ДКА и возвращает токены с позициями.
2. [LL(1)-парсер](src/hohotunchik/ast/ll1.py) строит AST по [грамматике Funny](src/hohotunchik/ast/grammar.txt). В JSON у каждого узла есть вид `node`, у исходных конструкций есть позиция. Присваивание `a[i] = v` становится узлом присваивания `a = set(a, i, v)` с пометкой `sugar` у вызова. [Проверка типов](src/hohotunchik/ast/type_checker.py) проверяет имена, вызовы и присваивания, выводит типы локальных переменных и добавляет типы выражений.
3. [Построение IR](src/hohotunchik/ir/lower.py) превращает типизированный AST в трёхадресные инструкции с базовыми блоками. [Оптимизатор](src/hohotunchik/ir/optimize.py) сворачивает и распространяет константы, упрощает выражения, удаляет недостижимые блоки и ненужные записи. [Анализ IR](src/hohotunchik/ir/analysis.py) строит CFG, вычисляет живость и раскрашивает граф конфликтов временных.
4. [JVM-эмиттер](src/hohotunchik/jvm/emit.py) берёт список [IR-функций](src/hohotunchik/ir/model.py). У каждой есть параметры, возвращаемые переменные, таблица типов и упорядоченные базовые блоки с инструкциями. Эмиттер назначает локальные слоты, по живости на входе определяет, каким числовым переменным нужен начальный ноль, затем записывает сигнатуры и байткод методов в один класс.

## Целевая платформа и ABI

- Из одного модуля Funny компилятор напрямую генерирует один `public final` класс в формате JVM `.class`. Каждая функция становится `public static` методом с тем же именем.
- Типы параметров, переменных и результатов Funny — `int` и `int[]`. У параметров и результатов типы указаны явно. `int` отображается в 32-битный JVM `int` с переполнением. Массив Funny `int[]` представлен объектом `ImmutableIntArray`. [Рантайм массивов](src/hohotunchik/jvm/ImmutableIntArray.java)
- Параметры, включая массивы, доступны только для чтения. Проверка типов отклоняет присваивание параметру и обновление его элементов.
- В начале вызова локальные и возвращаемые переменные типа `int[]` получают пустые массивы из `ImmutableIntArray.of()`. Это касается и локальных с выведенным типом. В байткоде эмиттер передаёт фабрике пустой JVM-массив через дескриптор `([I)LImmutableIntArray;`. Значения параметров передаёт вызывающая сторона.
- При `b = a; b[i] = v;` переменная `b` сначала получает ссылку на неизменяемый массив. Затем `with(i, v)` копирует данные в массив длины `max(length(), i + 1)`, сохраняет новое значение в позиции `i` и возвращает новый объект. JVM заполняет пропуски нулями. Эмиттер сохраняет результат обратно в `b`, а `a` сохраняет прежнее значение.

Эмиттер использует class-файл версии 49. При загрузке такого класса JVM проверяет байткод с выводом типов из инструкций. [Спецификация JVM §4.10.2](https://docs.oracle.com/javase/specs/jvms/se25/html/jvms-4.html#jvms-4.10.2)

`compile` собирает совместимый рантайм массивов из встроенного Java-исходника, если выходного класса ещё нет или исходник новее. Для запуска с рантаймом курса поставь JAR первым в classpath. [Скачать `funny-runtime.jar`](https://github.com/nsu-fit/TVDSL/blob/main/project/runtime/funny-runtime.jar?raw=true)

### Возврат значений

| Объявление Funny | Результат на JVM |
| --- | --- |
| `returns value:int` | `int` |
| `returns values:int[]` | `ImmutableIntArray` |
| `returns lo:int, hi:int` | `int[]` из двух элементов |
| `returns size:int, grown:int[]` | `Object[]` из `Integer` и `ImmutableIntArray` |

Позиции элементов кортежа соответствуют порядку объявления в `returns`. Для вызова `lo, hi = pair(n)` эмиттер читает два элемента из JVM-массива в переменные Funny. Для кортежа с массивами он упаковывает целые в `Integer` и восстанавливает исходные типы при распаковке. [Кортеж из целых](tests/fixtures/project/tuple_calls.funny) · [Смешанный кортеж](tests/fixtures/project/growarray.funny)

### Проверки и исключения

Компилятор проверяет имена, типы, аргументы, число результатов и попытки записи в параметры. JVM проверяет деление на ноль (`ArithmeticException`) и границы при чтении массива (`ArrayIndexOutOfBoundsException`). Рантайм проверяет отрицательный индекс записи и выбрасывает `ArrayIndexOutOfBoundsException`.

Контракты, формулы, `assert` и `assume` разбираются и проверяются семантически. Генерация исполняемого кода использует предусмотренный проектом режим без проверок аннотаций во время выполнения.

## Контрольные точки

### T0 · лексер, AST и вывод типов

[Тесты лексера и парсера](tests/test_homework_examples.py) сверяют эталонные токены, AST и синтаксические ошибки. В [фикстуре роста массива](tests/fixtures/project/growarray.funny) отдельно проверяются токены выражения `r[0] = 42`, его преобразование в вызов `set` и вывод типа `int[]` для локальной переменной `inferred`. [Проверки фикстуры](tests/test_project.py)

### T1 · семантика, IR и JVM

Ошибочные программы проходят через `compile`. Тест сверяет сообщения, номера строк и столбцов и проверяет, что после ошибки папка сборки пуста. Ожидаемая диагностика лежит рядом с исходниками в файлах `.txt`. [Фикстуры ошибок компиляции](tests/fixtures/project/invalid)

В [примере оптимизаций](tests/fixtures/hw4/optimization_showcase.funny) есть сворачивание констант, удаление мёртвых присваиваний и недостижимой ветки. [Эталон IR и CFG до и после](tests/fixtures/hw4/optimization_showcase.ir)

```sh
uv run ir-builder tests/fixtures/hw4/optimization_showcase.funny
```

Арифметика, `if`, `while`, рекурсия и короткое замыкание проверяются с оптимизациями и без них. [Фикстура control_flow.funny](tests/fixtures/project/control_flow.funny)

### Финал · массивы, кортежи и запуск

```sh
uv run python -m unittest discover -s tests -v
uv run python -m unittest discover -s tests -p test_project.py -v
```

- Сквозные сценарии запускают функции через `Runner.java` с оптимизациями и без них. Тест сверяет вывод или тип ожидаемого JVM-исключения. [Аргументы и ожидаемые результаты](tests/fixtures/project/jvm_cases.json)
- Java-клиент запускается с `-Xverify:all` и проверяет `public final` класс, `public static` методы, копирование массивов, типы и порядок результатов кортежей. [Проверки Java ABI](tests/fixtures/project/ProjectProbe.java)

В `tests/fixtures/project` лежат десять пар `.funny` и `.class`. Тест заново компилирует исходники и сравнивает байты с эталонами обычной сборки. Пары можно открыть в VS Code для сравнения исходника с декомпиляцией. Файлы ручной сборки находятся в игнорируемом каталоге `out/`. [Папка фикстур](tests/fixtures/project) · [Тесты проекта](tests/test_project.py)

Два примера с контрактами можно запустить вручную. У `reverse` проверяются массивы длины 1, 4 и 5, а при `n = 4` и массиве длины 3 ожидается исключение при чтении элемента. У `sqrt` проверяются ноль, полный квадрат и число между квадратами. Строку и число вне диапазона JVM `int` отклоняет `Runner` до вызова функции. [reverse.funny](tests/fixtures/project/reverse.funny) · [sqrt.funny](tests/fixtures/project/sqrt.funny) · [Сценарии](tests/fixtures/project/jvm_cases.json)

```sh
uv run hohotunchik run tests/fixtures/project/reverse.funny main '[1, 2, 3, 4]' 4
# [4, 3, 2, 1]

uv run hohotunchik run tests/fixtures/project/sqrt.funny main 26
# 5

uv run hohotunchik run tests/fixtures/project/growarray.funny appendAndSize '[3, 5]' 7
# [3, [3, 5, 7]]
```

## Сборка и запуск демо

Funny-модуль считает сумму и максимум оценок, а затем повышает первую оценку на 7. Java-клиент вызывает методы сгенерированного класса и печатает результат. [scores.funny](demo/scores.funny) · [Demo.java](demo/Demo.java)

Для команд ниже `javac`, `java` и `javap` должны быть в `PATH`.

### 1. Скомпилировать Funny в `.class`

```bash
uv run hohotunchik compile demo/scores.funny --class-name ScoreModule -o out/demo
```

В `out/demo` появятся `ScoreModule.class` и рантайм массивов `ImmutableIntArray.class`.

### 2. Запустить код

```bash
javac -cp out/demo -d out/demo demo/Demo.java
java -cp out/demo Demo
```

`javac` собирает `Demo.class` с доступом к `ScoreModule.class`. Команда `java` запускает `Demo.main()`, который вызывает функции Funny.

```text
Original scores: [8, 12, 10] (total=30, best=12)
Improved scores: [15, 12, 10] (total=37, best=15)
Original after update: [8, 12, 10]
```

### 3. Посмотреть байткод `ScoreModule.class`

```bash
javap -classpath out/demo -c -s ScoreModule | tee out/demo/ScoreModule.bytecode.txt
```

`javap` показывает сигнатуры (`-s`) и инструкции JVM (`-c`). Вывод виден в терминале и сохраняется в `out/demo/ScoreModule.bytecode.txt`.
