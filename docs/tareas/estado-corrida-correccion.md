# estado-corrida-correccion

- Resultado: aceptada
- Rama: `fix/estado-corrida-correccion`
- Camino: `directo`
- SHA base: `27708a72cd9798bdcdebe176501fbf07a27795d2`
- HEAD: `96f1ef800a5c500145b2535ca610d55372c0828a`
- Rondas de revisión: 1
- Devoluciones: 0

## Qué se pidió
- Título: `launch.py estado acepta las corridas de corrección`
- Descripción: `` `launch.py estado <run_id>` falla con las corridas de corrección (`/fabrica:corregir`): termina con código 2 y el error «resultado.json no describe una corrida válida: la rama feature/X no corresponde al trabajo X-c1 de la corrida X-c1-<fecha>» (mensaje RESCUE_MISMATCH, sandbox/launch.py:265). En una corrida de corrección el pedido trae continue_branch y el job_id lleva sufijo (-c1, -c2…), así que la rama es la de continue_branch y no se deriva del job_id. Caso real: corrida sandbox-node-version-proyecto-c1-20261220-201931, rama feature/sandbox-node-version-proyecto. Probablemente afecta también a `launch.py rescatar` y a cualquier otra validación que derive la rama del job_id. ``
- Criterio 1: `` `launch.py estado <run_id>` de una corrida de corrección (job_id con sufijo -cN y rama de continue_branch) imprime el estado, el resultado, la rama y el PR, y sale con 0; hay una prueba de regresión con ese caso. ``
- Criterio 2: `` `launch.py rescatar <run_id>` y toda otra validación que compare la rama con el job_id aceptan la rama de continue_branch de una corrida de corrección; con prueba. ``
- Criterio 3: `La validación sigue rechazando un resultado.json cuya rama no corresponde ni al job_id ni al continue_branch registrado de esa corrida (no se debilita: prueba que lo demuestre).`
- Criterio 4: `Las corridas normales (sin continue_branch) siguen funcionando igual; las pruebas existentes de estado y rescatar pasan sin debilitarse.`
- Criterio 5: `docs/sandbox.md (y README.md o AGENTS.md si corresponde) quedan al día según R-09.`

## Qué se hizo
- `test(estado-corrida-correccion): 🔴 estado y rescatar aceptan la rama de continue_branch`
- `fix(estado-corrida-correccion): 🟢 estado y rescatar aceptan la rama de continue_branch`
- `chore(estado-corrida-correccion): versión 1.5.2`

## Archivos
- cambiado: `.claude-plugin/plugin.json`
- cambiado: `CHANGELOG.md`
- cambiado: `docs/sandbox.md`
- cambiado: `sandbox/launch.py`
- cambiado: `tests/test_sandbox_launch_correction.py`

## Cómo verificarlo
- `` `launch.py estado <run_id>` de una corrida de corrección (job_id con sufijo -cN y rama de continue_branch) imprime el estado, el resultado, la rama y el PR, y sale con 0; hay una prueba de regresión con ese caso. ``
- `` `launch.py rescatar <run_id>` y toda otra validación que compare la rama con el job_id aceptan la rama de continue_branch de una corrida de corrección; con prueba. ``
- `La validación sigue rechazando un resultado.json cuya rama no corresponde ni al job_id ni al continue_branch registrado de esa corrida (no se debilita: prueba que lo demuestre).`
- `Las corridas normales (sin continue_branch) siguen funcionando igual; las pruebas existentes de estado y rescatar pasan sin debilitarse.`
- `docs/sandbox.md (y README.md o AGENTS.md si corresponde) quedan al día según R-09.`

## Observaciones menores
- `reviewer`: ``Conviene endurecer la validación. Hoy el `continue_branch` que se lee de `resultado.json`, que el código trata como entrada no confiable, solo se compara con `branch` del mismo archivo. Aplicarle también `request_module.check_continue_branch(continued, <kind de la rama>, job_id)` impediría que un resultado de corrida normal "registre" la rama de otro trabajo. Cumple el criterio tal como está escrito, y para falsificarlo haría falta escribir en el host — `sandbox/launch.py:1952-1971`, `sandbox/launch.py:2003`.``
- `reviewer`: `` `test_rescatar_of_a_correction_run_accepts_the_branch_of_continue_branch` espera `EXIT_USAGE` y solo comprueba que falte el texto de "no describe una corrida válida". Sería más sólido verificar en positivo el paso que viene después de la validación — `tests/test_sandbox_launch_correction.py:531-538`. ``
- `reviewer`: ``La prueba de `estado` comprueba la rama y el PR, pero no las líneas de estado y resultado que también pide el criterio — `tests/test_sandbox_launch_correction.py:512-519`.``
- `reviewer`: ``Una corrida antigua cuyo pedido en `.harness/pedidos/` ya no exista seguirá fallando. El implementer ya lo declara como límite conocido.``

## Fallas previas, no atribuibles a la etapa
- `tests.test_sandbox_node_install::test_a_good_tarball_installs_without_the_data_filter`
- `tests.test_traces_web::test_read_hash_returns_only_the_run_even_for_an_old_hash_with_a_phase`
- `tests.test_traces_web::test_read_hash_returns_null_for_an_empty_or_malformed_hash`
- `tests.test_traces_web::test_write_hash_writes_only_the_run`

## Pruebas existentes modificadas o borradas
- `tests/test_sandbox_launch_correction.py`

## Costo
- Gasto: 1.06 USD de 20.00 USD
- Tiempo: 702 s
- Agentes: 2