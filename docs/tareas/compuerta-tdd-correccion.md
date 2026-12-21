# compuerta-tdd-correccion

- Resultado: aceptada
- Rama: `fix/compuerta-tdd-correccion`
- Camino: `completo`
- SHA base: `27708a72cd9798bdcdebe176501fbf07a27795d2`
- HEAD: `fd3de7b4c8e4b90246839df63759adadb98eaf1b`
- Rondas de revisión: 2
- Devoluciones: 2

## Qué se pidió
- Título: `La compuerta TDD admite corridas de corrección sin código nuevo`
- Descripción: ``En una corrida de corrección (`/fabrica:corregir`, pedido con continue_branch) la compuerta TDD de coordinator/gates.py devolvió el trabajo tres veces y la corrida terminó no aceptada (three_rejections) sin ninguna ronda de revisión. Caso real: corrida sandbox-node-version-proyecto-c1-20261220-201931 (trazas en .harness/corridas/sandbox-node-version-proyecto-c1-20261220-201931/traces.db, eventos gate). Dos problemas: (1) en la primera ronda el implementer rotuló sus commits `revisión 1:` y la compuerta respondió «El commit X es de la ronda 1, pero la ronda actual es la 0» (TDD_FUTURE_ROUND_MESSAGE) sin que el encargo de la corrida de corrección dejara claro qué ronda usar; (2) en las rondas siguientes exigió «La primera ronda no tiene un commit rojo / verde», aunque la observación de la corrección solo pedía pruebas de caracterización y documentación sobre código que ya estaba en la rama, por lo que un par 🔴/🟢 era imposible. T-12 ya contempla casos especiales (pruebas de caracterizació…[recortado 91]``
- Criterio 1: `En una corrida de corrección cuya primera ronda solo agrega pruebas de caracterización y documentación (sin código de producción nuevo), la compuerta TDD pasa y el trabajo llega a los revisores; prueba de regresión que reproduce el caso real.`
- Criterio 2: `En una corrida de corrección que sí cambia código de producción, la compuerta sigue exigiendo un 🔴 con solo pruebas antes del 🟢; prueba que lo demuestre.`
- Criterio 3: `El encargo que recibe el implementer en una corrida de corrección dice explícitamente qué ámbito y qué número de ronda (o ninguno) llevan sus commits en la primera ronda, y la compuerta acepta exactamente eso; prueba del texto del encargo y de la compuerta.`
- Criterio 4: `Si el implementer usa un número de ronda equivocado, el mensaje de la compuerta dice cuál es el correcto, para que la devolución se pueda corregir en un solo intento.`
- Criterio 5: `Las corridas normales (sin continue_branch) mantienen las reglas actuales de la compuerta; las pruebas existentes de coordinator/gates.py pasan sin debilitarse.`
- Criterio 6: `docs/coordinador.md, AGENTS.md y la regla T-12 de skills/testing-standards quedan coherentes con el comportamiento nuevo (R-09).`

## Qué se hizo
- `test(compuerta-tdd-correccion-E1): 🔴 la compuerta TDD admite la primera ronda de una corrección`
- `fix(compuerta-tdd-correccion-E1): 🟢 la compuerta TDD admite la primera ronda de una corrección`
- `docs(compuerta-tdd-correccion-E1): revisión 1: AGENTS.md vuelve a quedar bajo el límite de tamaño`
- `docs(compuerta-tdd-correccion-E1): revisión 2: la regla de los pedidos sin camino vive en docs/coordinador.md`
- `test(compuerta-tdd-correccion-E1): revisión 2: el encargo fija la caracterización sin 🔴 y el feat 🟢 (caracterización, sin rojo)`
- `chore(compuerta-tdd-correccion-E1): versión 1.5.2`

## Archivos
- cambiado: `.claude-plugin/plugin.json`
- cambiado: `AGENTS.md`
- cambiado: `CHANGELOG.md`
- cambiado: `coordinator/briefs.py`
- cambiado: `coordinator/gates.py`
- cambiado: `coordinator/review_cycle.py`
- cambiado: `docs/coordinador.md`
- cambiado: `skills/testing-standards/SKILL.md`
- cambiado: `tests/test_coordinator_briefs.py`
- cambiado: `tests/test_coordinator_gates.py`
- cambiado: `tests/test_coordinator_review_cycle.py`

## Cómo verificarlo
- `python -m pytest tests/test_coordinator_gates.py tests/test_coordinator_review_cycle.py tests/test_coordinator_briefs.py tests/test_coordinator_run_flow.py`
- `python -m pytest --cov --cov-branch --cov-report=xml`
- `diff-cover coverage.xml --compare-branch=<base> --fail-under=80`
- `mutmut sobre una copia de coordinator/gates.py en el scratchpad, con tests/test_coordinator_gates.py como runner (PY-07, umbral de T-11)`

## Observaciones menores
- `reviewer`: ``El ayudante `tdd` de `tests/test_coordinator_gates.py:172-175` sigue con la rama `if correction:`, que no hace falta. El implementer decidió no cambiarla — `tests/test_coordinator_gates.py:172`.``
- `reviewer`: ``Siguen las líneas nuevas de más de 120 caracteres. El proyecto no tiene un límite configurado — `coordinator/briefs.py:100`, `coordinator/gates.py:66`.``
- `test-reviewer`: ``En el rojo, la prueba de briefs falla con `StopIteration` y la de review_cycle con `IndexError`. No son fallos de aserción, aunque ambas apuntan a la ausencia del comportamiento nuevo — `tests/test_coordinator_briefs.py:1252`, `tests/test_coordinator_review_cycle.py:525`.``

## Fallas previas, no atribuibles a la etapa
- `tests.test_sandbox_node_install::test_a_good_tarball_installs_without_the_data_filter`
- `tests.test_traces_web::test_read_hash_returns_only_the_run_even_for_an_old_hash_with_a_phase`
- `tests.test_traces_web::test_read_hash_returns_null_for_an_empty_or_malformed_hash`
- `tests.test_traces_web::test_write_hash_writes_only_the_run`

## Pruebas existentes modificadas o borradas
- `tests/test_coordinator_briefs.py`
- `tests/test_coordinator_gates.py`
- `tests/test_coordinator_review_cycle.py`

## Costo
- Gasto: 3.81 USD de 20.00 USD
- Tiempo: 960 s
- Agentes: 9