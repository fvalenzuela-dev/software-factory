# sandbox-node-version-proyecto

- Resultado: no aceptada
- Motivo: El implementer no entregó un resultado legible.
- Rama: `feature/sandbox-node-version-proyecto`
- Camino: `completo`
- SHA base: `24eba11907d46427167c612f2cbcee9ae95e1e3a`
- HEAD: `3aa6df306a838094bb2c418fd6e103c1303eaf5c`
- Rondas de revisión: 0
- Devoluciones: 0

## Qué se pidió
- Título: `El sandbox usa la versión de Node que declara cada proyecto`
- Descripción: `Hoy sandbox/Dockerfile:16 instala nodejs y npm de Debian por apt, sin versión fija, y eso da Node 20. Los proyectos Node 26 corren con Node 20, y ya salió Node 27, al que hay que migrar por seguridad. Se pide que, al lanzar una corrida (/fabrica:lanzar, /fabrica:corregir y /fabrica:probar --aislado), el sandbox detecte la versión de Node que declara el proyecto y la instale desde el binario oficial de nodejs.org, con su checksum verificado, antes de ejecutar código de la rama, porque ese código no es de confianza. Claude Code dentro del contenedor no debe depender de la versión del proyecto.`
- Criterio 1: `La versión de Node del proyecto se detecta en este orden: .nvmrc, luego .node-version y luego engines.node de package.json; hay pruebas para cada fuente y para la precedencia entre ellas.`
- Criterio 2: `La versión detectada se instala con el binario oficial de nodejs.org y se verifica contra SHASUMS256.txt; si el checksum no coincide, la corrida falla con un error claro y no usa ese binario (cubierto por pruebas).`
- Criterio 3: `La instalación de Node ocurre antes de ejecutar cualquier código de la rama (instalación de dependencias, pruebas o arranque) y después de aplicar el cortafuegos.`
- Criterio 4: `Si el proyecto no declara versión, se usa un valor por defecto fijo, definido en un solo lugar y documentado, que es la línea LTS vigente con parches de seguridad (nunca Node 20).`
- Criterio 5: `Un valor de versión inválido o malicioso (por ejemplo con ;, $(), espacios, rutas o saltos de línea) se rechaza con un mensaje claro y nunca llega a un comando del shell; hay pruebas con esos casos.`
- Criterio 6: `Claude Code sigue funcionando dentro del contenedor con su propio Node, independiente de la versión del proyecto.`
- Criterio 7: `nodejs.org se agrega a sandbox/allowed_domains.txt solo si la descarga ocurre con el cortafuegos activo, y la lista sigue pasando su validación.`
- Criterio 8: `El flujo aplica a /fabrica:lanzar, /fabrica:corregir y /fabrica:probar --aislado.`
- Criterio 9: `docs/sandbox.md, README.md y AGENTS.md quedan al día según R-09.`

## Qué se hizo
- `test(sandbox-node-version-proyecto-E1): 🔴 Node del proyecto en el sandbox`
- `feat(sandbox-node-version-proyecto-E1): 🟢 Node del proyecto en el sandbox`

## Archivos
- cambiado: `AGENTS.md`
- cambiado: `CHANGELOG.md`
- cambiado: `README.md`
- cambiado: `board/traces.js`
- cambiado: `commands/probar.md`
- cambiado: `docs/sandbox.md`
- cambiado: `sandbox/Dockerfile`
- cambiado: `sandbox/allowed_domains.txt`
- cambiado: `sandbox/docker_command.py`
- cambiado: `sandbox/experiments.py`
- cambiado: `sandbox/launch.py`
- cambiado: `sandbox/launch_steps.py`
- cambiado: `sandbox/node_install.py`
- cambiado: `sandbox/node_version.py`
- cambiado: `sandbox/probar.py`
- cambiado: `tests/sandbox_support.py`
- cambiado: `tests/test_sandbox_experiments.py`
- cambiado: `tests/test_sandbox_factory_experiments.py`
- cambiado: `tests/test_sandbox_firewall.py`
- cambiado: `tests/test_sandbox_image.py`
- cambiado: `tests/test_sandbox_launch.py`
- cambiado: `tests/test_sandbox_launch_correction.py`
- cambiado: `tests/test_sandbox_launch_steps.py`
- cambiado: `tests/test_sandbox_node_install.py`
- cambiado: `tests/test_sandbox_node_version.py`
- cambiado: `tests/test_sandbox_probar.py`

## Cómo verificarlo
- `python3 -m pytest tests/test_sandbox_node_version.py tests/test_sandbox_node_install.py`
- `python3 -m pytest tests/test_sandbox_experiments.py tests/test_sandbox_launch.py tests/test_sandbox_launch_correction.py tests/test_sandbox_probar.py tests/test_sandbox_launch_steps.py tests/test_sandbox_firewall.py tests/test_sandbox_image.py`
- `python3 -m pytest`
- `python3 -m pytest --cov --cov-branch --cov-report=xml && diff-cover coverage.xml --compare-branch=<base> --fail-under=80`
- `python3 sandbox/firewall.py --dry-run (la lista con nodejs.org se valida sin errores)`
- `mutmut sobre una copia de sandbox/node_version.py y sandbox/node_install.py en el scratchpad, con sus pruebas unitarias (PY-07, umbral de T-11)`
- `Manual, si hay Docker: docker build -t fabrica-sandbox sandbox/ y luego 'claude --version' dentro del contenedor con y sin /opt/node-project instalado`

## Por qué no se aceptó
- Detalle: `El implementer no entregó una respuesta usable: cortado por el tope de tiempo del agente`

## Pruebas existentes modificadas o borradas
- `tests/sandbox_support.py`
- `tests/test_sandbox_experiments.py`
- `tests/test_sandbox_factory_experiments.py`
- `tests/test_sandbox_firewall.py`
- `tests/test_sandbox_image.py`
- `tests/test_sandbox_launch.py`
- `tests/test_sandbox_launch_correction.py`
- `tests/test_sandbox_launch_steps.py`
- `tests/test_sandbox_probar.py`

## Costo
- Gasto: 9.27 USD de 20.00 USD
- Tiempo: 1095 s
- Agentes: 3
- `fabrica:implementer`: costo estimado con el uso de su sesión