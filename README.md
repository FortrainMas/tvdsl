# Hohotunchik

Компилятор Funny для JVM на Python.

## Сборка и запуск

Команды выполняются из папки `tvdsl_project`. `compile` собирает `.class` в каталог из `-o`. `java` запускает `Main.java` и ищет собранные классы в каталоге из `-cp`.

### Обновление массива

```sh
uv run hohotunchik compile examples/java_interop/FunnyArrays.funny -o out/java-interop/funny
java -cp out/java-interop/funny examples/java_interop/Main.java
```

В `out/java-interop/funny` появятся `FunnyArrays.class` и рантайм `ImmutableIntArray.class`. Java вызывает `FunnyArrays.putAt`, который записывает `9` по индексу `4` и возвращает расширенный массив.

```text
Original: [3, 2]
Updated: [3, 2, 0, 0, 9]
Updated length: 5
```

### Reverse

```sh
uv run hohotunchik compile examples/reverse/Reverse.funny -o out/reverse
java -cp out/reverse examples/reverse/Main.java
```

В `out/reverse` появятся `Reverse.class` и `ImmutableIntArray.class`.

```text
Original: [1, 2, 3, 4]
Reversed: [4, 3, 2, 1]
```

### Sqrt

```sh
uv run hohotunchik compile examples/sqrt/Sqrt.funny -o out/sqrt
java -cp out/sqrt examples/sqrt/Main.java
```

В `out/sqrt` появится `Sqrt.class`. Java передаёт `26`.

```text
5
```

### Многозначный возврат

```sh
uv run hohotunchik compile examples/pair/Pair.funny -o out/pair
java -cp out/pair examples/pair/Main.java
```

`pair(-2)` возвращает два числа в JVM `int[]`. Функция `unpack` вызывает `pair` из Funny и складывает оба результата.

```text
Pair: [-3, -1]
Sum: -4
```

### Деление на ноль

```sh
uv run hohotunchik compile examples/divide/Divide.funny -o out/divide
java -cp out/divide examples/divide/Main.java
```

Java вызывает `Divide.divide(10, 0)`. JVM завершает вызов с исключением. Первая строка вывода выглядит так.

```text
Exception in thread "main" java.lang.ArithmeticException: / by zero
```

## Просмотр байткода

После сборки выбери команду для нужного примера. `javap` покажет дескрипторы методов и инструкции JVM.

- Обновление массива — `javap -classpath out/java-interop/funny -c -s FunnyArrays`
- Reverse — `javap -classpath out/reverse -c -s Reverse`
- Sqrt — `javap -classpath out/sqrt -c -s Sqrt`
- Многозначный возврат — `javap -classpath out/pair -c -s Pair`
- Деление на ноль — `javap -classpath out/divide -c -s Divide`

## Что сделано в проекте

- **Генерация JVM-класса.** Эмиттер берёт IR функций, назначает локальные слоты, вычисляет смещения переходов и записывает таблицу констант, дескрипторы и байткод. Один модуль Funny даёт один `public final` класс. Каждая функция становится `public static` методом с тем же именем. [Эмиттер](src/hohotunchik/jvm/emit.py) · [Формат .class](src/hohotunchik/jvm/classfile.py)
- **Массивы.** `int` отображается в JVM `int`, а `int[]` — в `ImmutableIntArray`. Параметры доступны только для чтения. Локальные и возвращаемые массивы начинают вызов пустыми. Запись `b[i] = v` превращается в `b = b.with(i, v)`. Рантайм копирует массив, расширяет его при необходимости и заполняет пропуски нулями. [Рантайм массивов](src/hohotunchik/jvm/ImmutableIntArray.java)
- **Кортежи.** Несколько целых результатов возвращаются как `int[]` в порядке `returns`. Вызов `lo, hi = pair(n)` раскладывает элементы по переменным. Для кортежей с массивами используется `Object[]`. [Пример кортежного вызова](tests/fixtures/project/tuple_calls.funny)
- **Ошибки.** Компилятор сообщает ошибки исходника с номерами строк и столбцов. Деление на ноль даёт `ArithmeticException`, чтение за границами и запись по отрицательному индексу — `ArrayIndexOutOfBoundsException`. Аннотации проходят проверку типов при компиляции.

## Тесты проекта

```sh
uv run python -m unittest discover -s tests -p test_project.py -v
```

Тесты заново собирают `.funny` из папки фикстур и сравнивают результат с эталонными `.class`. В `jvm_cases.json` указаны функции, аргументы и ожидаемый вывод или исключение. Эти сценарии прогоняются с оптимизациями и без. [Тесты проекта](tests/test_project.py) · [Фикстуры](tests/fixtures/project) · [Сценарии JVM](tests/fixtures/project/jvm_cases.json)

Для ручного запуска фикстуры команда `run` собирает временный класс и вызывает функцию с указанными аргументами. `unpack(-2)` выводит `-4`. [Runner.java](src/hohotunchik/jvm/Runner.java)

```sh
uv run hohotunchik run tests/fixtures/project/tuple_calls.funny unpack -2
```
