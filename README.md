# Hohotunchik

Hohotunchik компилирует Funny в байткод JVM. CLI показывает токены, AST и промежуточный код, собирает `.class` и запускает выбранную функцию.

## Запуск

Из папки `tvdsl_project` нужен Python 3.12+. Сборка классов с массивами и команда `run` используют JDK 11+. Если JDK установлен отдельно, укажи его корневую папку в `JAVA_HOME`.

```sh
export PYTHONPATH=src
python3 -m hohotunchik lex examples/good_precedence.funny
python3 -m hohotunchik check examples/good_precedence.funny
python3 -m hohotunchik ir examples/good_while_basic.funny
python3 -m hohotunchik compile examples/good_recursion_fact.funny -o out
python3 -m hohotunchik run examples/good_recursion_fact.funny fact 5
python3 -m hohotunchik run examples/good_minmax_normalize.funny normalize '[9, 1, 4]'
python3 -m unittest discover -s tests -v
```

После установки пакета через `python3 -m pip install .` те же команды доступны как `hohotunchik`. `compile --class-name Name` задаёт имя класса. У `compile` и `run` флаг `--no-opt` отключает оптимизации. Команда `parse` показывает AST до проверки типов.

Команда `ir` выводит JSON с промежуточным кодом до и после оптимизаций, графом потока управления, живостью и раскраской временных. Тот же отчёт в текстовом виде можно получить командой `uv run ir-builder examples/good_while_basic.funny`.

## Как устроен компилятор

1. [Лексер](src/hohotunchik/lexer/lexer.py) читает исходник по минимизированному ДКА и возвращает токены с позициями.
2. [LL(1)-парсер](src/hohotunchik/ast/ll1.py) строит AST по [грамматике Funny](src/hohotunchik/ast/grammar.txt). [Проверка типов](src/hohotunchik/ast/type_checker.py) проверяет имена, вызовы и присваивания, а также выводит типы локальных переменных.
3. [Построение IR](src/hohotunchik/ir/lower.py) превращает типизированный AST в трёхадресные инструкции с базовыми блоками. [Оптимизатор](src/hohotunchik/ir/optimize.py) сворачивает и распространяет константы, упрощает выражения, удаляет недостижимые блоки и ненужные записи. [Анализ IR](src/hohotunchik/ir/analysis.py) строит CFG, вычисляет живость и раскрашивает граф конфликтов временных.
4. [JVM-эмиттер](src/hohotunchik/jvm/emit.py) переводит инструкции и переходы в байткод и собирает методы в один класс.

## Целевая платформа и ABI

- Из одного модуля Funny компилятор напрямую генерирует один `public final` класс в формате JVM `.class`. Каждая функция становится `public static` методом с тем же именем.
- `int` языка Funny отображается в 32-битный JVM `int` с переполнением. Массив Funny `int[]` представлен объектом [ImmutableIntArray](src/hohotunchik/jvm/ImmutableIntArray.java).
- Параметры, включая массивы, доступны только для чтения. Проверка типов отклоняет присваивание параметру и обновление его элементов.
- При `b = a; b[i] = v;` переменная `b` сначала получает ссылку на неизменяемый массив. Затем `with(i, v)` создаёт новый `ImmutableIntArray` с изменённым элементом. Исходный массив, на который ссылается `a`, сохраняет свои значения.
- Кортеж из целых возвращается как JVM `int[]` фиксированной длины. Длина равна числу результатов, а элементы идут в порядке объявления в `returns`. Для кортежей с массивами используется расширение ABI `Object[]`.
- Проверки времени выполнения поручены JVM. Деление на ноль вызывает `ArithmeticException`, выход за границы массива — `ArrayIndexOutOfBoundsException`.

Эмиттер использует class-файл версии 49. При загрузке такого класса JVM проверяет байткод с выводом типов из инструкций. [Спецификация JVM §4.10.2](https://docs.oracle.com/javase/specs/jvms/se25/html/jvms-4.html#jvms-4.10.2)

`compile` добавляет совместимый рантайм массивов, если он нужен и ещё отсутствует в выходной папке.

Контракты, формулы, `assert` и `assume` разбираются и проверяются семантически. Генерация исполняемого кода использует предусмотренный проектом режим без проверок аннотаций во время выполнения.

### Демонстрация вызова Funny из Java

В [scores.funny](demo/scores.funny) считаем сумму и максимум оценок, затем повышаем первую оценку на 7. [Demo.java](demo/Demo.java) напрямую вызывает статические методы сгенерированного `ScoreModule`.

Из каталога `tvdsl_project` с JDK в `PATH`:

```bash
uv run hohotunchik compile demo/scores.funny --class-name ScoreModule -o out/demo
javac -cp out/demo -d out/demo demo/Demo.java
java -cp out/demo Demo
```

```text
Original scores: [8, 12, 10] (total=30, best=12)
Improved scores: [15, 12, 10] (total=37, best=15)
Original after update: [8, 12, 10]
```

На первом шаге компилятор сам записывает `ScoreModule.class`. Для массивов он также собирает `ImmutableIntArray.class` из Java-рантайма. На втором шаге `javac` собирает `Demo.class` и проверяет сигнатуры вызовов по `ScoreModule.class`. На третьем JVM запускает `Demo.main()` со всеми тремя классами в `out/demo`. Для запуска функции по имени из командной строки команда `hohotunchik run` использует `Runner.java`.
