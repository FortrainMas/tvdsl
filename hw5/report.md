# HW5. Отчёт о проверках Spin

Модель [client_server.pml](client_server.pml) проверена в Spin 6.5.2. Каждый из двух режимов проверен по всем четырём LTL-свойствам отдельными запусками. Использован полный поиск с Partial Order Reduction и проверкой циклов принятия (`-a`). Предположения о справедливости отключены. Команды, формулы и параметры модели приведены в [README](README.md).

## Без защиты от повторов (`DEDUPLICATE=0`)

```text
pan: ltl formula at_most_once
pan:1: assertion violated  !( !((executions<=1))) (at depth 28)
pan: wrote client_server.pml.trail
Warning: Search not completed
State-vector 52 byte, depth reached 33, errors: 1
       25 states, stored

pan: ltl formula ack_after_apply
State-vector 52 byte, depth reached 49, errors: 0
       45 states, stored

pan: ltl formula one_outcome
State-vector 52 byte, depth reached 49, errors: 0
       45 states, stored

pan: ltl formula eventual_outcome
State-vector 52 byte, depth reached 49, errors: 0
       70 states, stored (95 visited)
```

Поиск для `at_most_once` остановился после первого нарушения. Остальные три проверки завершились с `errors: 0`.

## С защитой от повторов (`DEDUPLICATE=1`)

```text
pan: ltl formula at_most_once
State-vector 56 byte, depth reached 55, errors: 0
       48 states, stored

pan: ltl formula ack_after_apply
State-vector 56 byte, depth reached 55, errors: 0
       48 states, stored

pan: ltl formula one_outcome
State-vector 56 byte, depth reached 55, errors: 0
       48 states, stored

pan: ltl formula eventual_outcome
State-vector 56 byte, depth reached 55, errors: 0
       76 states, stored (104 visited)
```

## Контрпример к `at_most_once`

Сокращённый вывод `spin -t -p -g -l client_server.pml` после проверки без защиты. Пробелы в выводе выровнены для чтения.

```text
 8: proc 0 (Client:1) client_server.pml:23 (state 4) [requests!REQUEST,1]
    executions = 1
    lost_acks = 1
16: proc 0 (Client:1) client_server.pml:26 (state 7) [(timeout)]
24: proc 0 (Client:1) client_server.pml:23 (state 4) [requests!REQUEST,1]
    executions = 2
spin: trail ends after 29 steps
```

На шаге 8 клиент отправил запрос с ID `1`. Сервер выполнил операцию и потерял подтверждение. После `timeout` клиент повторил запрос с тем же ID на шаге 24. На шаге 28 сервер выполнил операцию второй раз, и условие `executions <= 1` стало ложным.

С защитой сервер запоминает ID после первой обработки. Повторный запрос с этим ID запускает только попытку подтверждения, поэтому счётчик обработок не увеличивается. В этой конфигурации выполняются все четыре проверенных свойства.
