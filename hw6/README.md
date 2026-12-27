# HW6. Логика Хоара и слабейшие предусловия

Тройка `{P} C {Q}` задаёт условия до и после блока `C`. `wp(C, Q)` — условие перед блоком, которое вычисляем подстановками с конца. Когда вместо блока остаётся пустая команда `skip`, из тройки `{P} skip {R}` получаем проверку `P ⇒ R`.

## 1. Максимум двух чисел

```funny
maximum(a:int, b:int)
    requires true
    returns r:int
    ensures r >= a and r >= b and (r == a or r == b)
{
    if (a >= b) {
        r = a;
    } else {
        r = b;
    }
}
```

```text
P = true
B = a ≥ b
Q = r ≥ a ∧ r ≥ b ∧ (r = a ∨ r = b)
```

**Ветки.**

```text
{P ∧ B}  r := a  {Q}
{P ∧ B}  skip    {Q[r ← a]}
wp(r := a, Q) = Q[r ← a] ≡ a ≥ b

{P ∧ ¬B}  r := b  {Q}
{P ∧ ¬B}  skip    {Q[r ← b]}
wp(r := b, Q) = Q[r ← b] ≡ b ≥ a

wp(ветвление, Q) ≡ (a ≥ b ⇒ a ≥ b) ∧ (a < b ⇒ b ≥ a) ≡ true.
```

Значит, функция возвращает максимум для любых `a` и `b`.

## 2. Целая часть квадратного корня

```funny
minus(a:int, b:int, c:int) =>
    (not(a >= b) or (a - b) * (a - b) <= c) and (not(a < b) or 0 <= c);

sqrt(n:int)
    requires 0 <= n and n < 2147395600
    returns x:int
    ensures 0 <= x and x * x <= n and n < (x + 1) * (x + 1)
    uses y:int
{
    x = 0;
    y = 0;
    while (y <= n)
        invariant 0 <= x and y == x * x and minus(x, 1, n)
    {
        y = y + 2 * x + 1;
        x = x + 1;
    }
    x = x - 1;
}
```

```text
g(x) = max(0, x−1)
P = 0 ≤ n < 46340²
B = y ≤ n
Q = 0 ≤ x ∧ x² ≤ n < (x+1)²
I = 0 ≤ x ∧ y = x² ∧ g(x)² ≤ n
```

В `minus(x, 1, n)` одна из двух скобок всегда истинна.

- При `x ≥ 1` вторая скобка истинна, а первая даёт `(x−1)² ≤ n`. Здесь `g(x) = x−1`.
- При `x < 1` первая скобка истинна, а вторая даёт `0 ≤ n`. Здесь `g(x) = 0`.

В обоих случаях остаётся условие `g(x)² ≤ n`.

**Вход в цикл.**

```text
{P}  x := 0; y := 0  {I}
{P}  x := 0          {I[y ← 0]}
{P}  skip            {I[y ← 0][x ← 0]}

wp(инициализация, I)
    ≡ 0 ≤ 0 ∧ 0 = 0² ∧ g(0)² ≤ n
    ≡ 0 ≤ n.

P ⇒ 0 ≤ n ⟵ истина
```

**Одна итерация.**

```text
{I ∧ B}  y := y+2x+1; x := x+1  {I}
{I ∧ B}  y := y+2x+1            {I[x ← x+1]}
{I ∧ B}  skip                   {I[x ← x+1][y ← y+2x+1]}

wp(тело, I) ≡ 0 ≤ x+1 ∧ y+2x+1 = (x+1)² ∧ g(x+1)² ≤ n.

I ∧ B
  ≡ (0 ≤ x ∧ y = x² ∧ g(x)² ≤ n) ∧ y ≤ n
  ⇒ 0 ≤ x ∧ y = x² ∧ y ≤ n
  ⇒ 0 ≤ x+1 ∧ y+2x+1 = x²+2x+1 ∧ g(x+1)² = y ∧ y ≤ n
  ⇒ 0 ≤ x+1 ∧ y+2x+1 = (x+1)² ∧ g(x+1)² ≤ n
  ≡ wp(тело, I).
```

Здесь `g(x+1) = max(0, x) = x`, так как `x ≥ 0`.

**Выход.**

```text
{I ∧ ¬B}  x := x−1  {Q}
{I ∧ ¬B}  skip      {Q[x ← x−1]}

wp(x := x−1, Q) ≡ 0 ≤ x−1 ∧ (x−1)² ≤ n ∧ n < x².

I ∧ ¬B
  ≡ (0 ≤ x ∧ y = x² ∧ g(x)² ≤ n) ∧ y > n
  ⇒ 0 ≤ x ∧ 0 ≤ g(x)² ≤ n < x²
  ⇒ 1 ≤ x ∧ g(x)² ≤ n < x²
  ⇒ 0 ≤ x−1 ∧ (x−1)² ≤ n ∧ n < x²
  ≡ wp(x := x−1, Q).
```

При `x ≥ 1` имеем `g(x) = x−1`.

**Завершение.**

```text
V  = max(0, n+1−y)
y′ = y+2x+1
V′ = max(0, n+1−y′)

I ∧ B
  ⇒ x ≥ 0 ∧ y ≤ n
  ⇒ V ≥ 1 ∧ y′ ≥ y+1
  ⇒ 0 ≤ V′ ≤ V−1 < V.
```

Над математическими целыми `wp(sqrt, Q) ≡ n ≥ 0`, поскольку при `n < 0` условие `Q` невыполнимо.

**Диапазон `int`.**

```text
P ∧ I ∧ B
  ⇒ 0 ≤ x ∧ x² = y ≤ n < 46340²
  ⇒ 0 ≤ x ≤ 46339
  ⇒ (x+1)² ≤ 2147395600.
```

Все операции тела помещаются в `int`.

Верхняя граница в `P` нужна для машинного исполнения. При `n ≥ 46340²` результат `46340` потребовал бы выхода с `x = 46341`. Поскольку `y ≡ x² (mod 2³²)`, при таком `x` переполненный квадрат отрицателен и цикл продолжается. Поэтому для 32-битного тела точный `wp(sqrt, Q) = P`.

## 3. Разворот массива

```funny
reverse(arr:int[], n:int)
    requires n == length(arr) and n > 0
    returns m:int[]
    ensures length(m) == n
        and forall(j:int | not(0 <= j and j < n) or m[j] == arr[n - 1 - j])
    uses i:int, t:int
{
    m = arr;
    i = 0;
    while (i < n / 2)
        invariant n == length(arr) and n > 0
            and length(m) == n and 0 <= i and i <= n / 2
            and forall(j:int | not(0 <= j and j < i)
                or (m[j] == arr[n - 1 - j] and m[n - 1 - j] == arr[j]))
            and forall(k:int | not(i <= k and k <= n - 1 - i) or m[k] == arr[k])
    {
        t = m[i];
        m[i] = m[n - 1 - i];
        m[n - 1 - i] = t;
        i = i + 1;
    }
}
```

```text
h = ⌊n/2⌋
P = n = length(arr) ∧ n > 0
B = i < h
Q = length(m) = n
  ∧ ∀j (0 ≤ j < n ⇒ m[j] = arr[n−1−j])

I = P
  ∧ length(m) = n
  ∧ 0 ≤ i ≤ h
  ∧ ∀j (0 ≤ j < i ⇒
          m[j] = arr[n−1−j] ∧ m[n−1−j] = arr[j])
  ∧ ∀j (i ≤ j ≤ n−1−i ⇒ m[j] = arr[j])
```

По `I` первые `i` пар уже обменяны, а середина совпадает с исходным массивом.

**Вход в цикл.**

```text
{P}  m := arr; i := 0  {I}
{P}  m := arr          {I[i ← 0]}
{P}  skip              {I[i ← 0][m ← arr]}

wp(инициализация, I) ≡ I[i ← 0][m ← arr].

I[i ← 0][m ← arr]
  ≡ P ∧ 0 ≤ h
    ∧ ∀j (0 ≤ j < 0 ⇒ arr[j] = arr[n−1−j] ∧ arr[n−1−j] = arr[j])
    ∧ ∀j (0 ≤ j ≤ n−1 ⇒ arr[j] = arr[j])
  ≡ P ∧ 0 ≤ h
  ≡ P.

P ⇒ wp(инициализация, I) ⟵ истина
```

**Одна итерация.** `k = n−1−i` — второй индекс обмена, `set(m, j, v)` — обновление элемента массива.

```text
D = 0 ≤ i < length(m)
  ∧ 0 ≤ k < length(m)

m₁ = set(m, i, m[k])
M  = set(m₁, k, m[i])

{I ∧ B}  тело  {I}
{I ∧ B}  skip  {D ∧ I[i ← i+1, m ← M]}

wp(тело, I) ≡ D ∧ I[i ← i+1, m ← M].

I ∧ B
  ≡ I ∧ i < h
  ⇒ I ∧ 0 ≤ i < k < n ∧ i+1 ≤ h
  ⇒ I ∧ D ∧ i+1 ≤ h ∧ m[i] = arr[i] ∧ m[k] = arr[k]
  ⇒ D ∧ I[i ← i+1, m ← M]
  ≡ wp(тело, I).
```

Индексы `i` и `k` лежат в старой середине. После обмена `M[i] = arr[k]` и `M[k] = arr[i]`. Длина и остальные элементы сохраняются, поэтому `I` выполняется для `i+1`.

**Выход.**

```text
{I ∧ ¬B}  skip  {Q}

wp(skip, Q) ≡ Q.

I ∧ ¬B
  ≡ I ∧ i ≥ h
  ⇒ I ∧ i = h
  ⇒ length(m) = n ∧ ∀j (0 ≤ j < n ⇒ m[j] = arr[n−1−j])
  ≡ Q.
```

При `i = h` все пары обменяны. При нечётном `n` средний элемент зеркален самому себе, потому что `n−1−h = h`. Получаем `Q`.

**Завершение.**

```text
V  = h−i
V′ = h−(i+1) = V−1

I ∧ B
  ⇒ 0 ≤ i < h
  ⇒ V ≥ 1
  ⇒ 0 ≤ V′ < V.
```

Индексы и новое значение `i` лежат между `0` и `n` и помещаются в `int`.

`wp(reverse, Q) = (n = length(arr))`, поскольку пустой массив тоже удовлетворяет `Q`. При меньшем `n` обмены сохраняют прежнюю длину, а при большем `n` получаем чтение за границами или пустой результат при `n = 1`. Выбранное `P` влечёт этот `wp`.

