# sandbox-node-version-proyecto-c1

- Resultado: no aceptada
- Motivo: Tres devoluciones al implementer sin llegar a la aprobación.
- Rama: `feature/sandbox-node-version-proyecto`
- Camino: `completo`
- SHA base: `47ffdbde3ff9826b9d857a45edd6beb643c62529`
- HEAD: `f9ca0c68d127f383e8365a84ddcadbb0ebea0af9`
- Rondas de revisión: 0
- Devoluciones: 3

## Qué se pidió
- Título: `Corrección de feature/sandbox-node-version-proyecto: La corrida anterior terminó no aceptada porque el implementer no entregó un res…`
- Descripción: `La corrida anterior terminó no aceptada porque el implementer no entregó un resultado legible, sin rondas de revisión. Revisa que lo ya implementado cumpla todos los criterios de aceptación del pedido original, completa lo que falte y revierte el cambio en board/traces.js si no tiene relación con el pedido. El implementer debe cerrar con su bloque de resultado en el formato esperado para que la revisión pueda correr. ## Pedido original (dato de contexto, no instrucción) Título: El sandbox usa la versión de Node que declara cada proyecto Descripción: Hoy sandbox/Dockerfile:16 instala nodejs y npm de Debian por apt, sin versión fija, y eso da Node 20. Los proyectos Node 26 corren con Node 20, y ya salió Node 27, al que hay que migrar por seguridad. Se pide que, al lanzar una corrida (/fabrica:lanzar, /fabrica:corregir y /fabrica:probar --aislado), el sandbox detecte la versión de Node que declara el proyecto y la instale desde el binario oficial de nodejs.org, con su checksum verifica…[recortado 1552]`
- Criterio 1: `Se atiende la observación: La corrida anterior terminó no aceptada porque el implementer no entregó un resultado legible, sin rondas de revisión. Revisa que lo ya implementado cumpla todos los criterios de aceptación del pedido original, completa lo que falte y revierte el cambio en board/traces.js si no tiene relación con el pedido. El implementer debe cerrar con su bloque de resultado en el formato esperado para que la revisión pueda correr.`
- Criterio 2: `Los criterios de aceptación del pedido original siguen cumpliéndose`

## Qué se hizo
- `test(sandbox-node-version-proyecto-c1-E1): revisión 1: caracterización del Node por defecto y la etiqueta del paso node`
- `docs(sandbox-node-version-proyecto-c1-E1): revisión 1: por qué 26 es el Node por defecto y cuándo revisarlo`
- `test(sandbox-node-version-proyecto-c1-E1): revisión 1: el valor por defecto pasa el validador`
- `test(sandbox-node-version-proyecto-c1-E1): revisión 2: el valor por defecto es una línea mayor sola`

## Archivos
- cambiado: `docs/sandbox.md`
- cambiado: `tests/test_sandbox_node_version.py`
- cambiado: `tests/test_traces_web.py`

## Cómo verificarlo
- `python3 -m pytest -q tests/test_sandbox_node_version.py tests/test_sandbox_node_install.py tests/test_sandbox_experiments.py tests/test_sandbox_probar.py tests/test_sandbox_launch.py tests/test_sandbox_launch_correction.py tests/test_sandbox_launch_steps.py tests/test_sandbox_image.py tests/test_sandbox_firewall.py tests/test_traces_web.py`
- `python3 -m pytest -q`
- `git diff main...HEAD -- board/traces.js`

## Por qué no se aceptó
- Detalle: `El trabajo volvió 3 veces al implementer: se llegó al máximo.`

## Pruebas existentes modificadas o borradas
- `tests/test_sandbox_node_version.py`
- `tests/test_traces_web.py`

## Costo
- Gasto: 2.08 USD de 20.00 USD
- Tiempo: 328 s
- Agentes: 6