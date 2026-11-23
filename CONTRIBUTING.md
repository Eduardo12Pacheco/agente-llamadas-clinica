# Cómo contribuir

Gracias por su interés en `agente-llamadas-clinica`. Este proyecto es una demostración de
portafolio de una clínica ficticia; no debe usarse con datos de pacientes reales.

## Requisitos

- Python 3.12.
- `uv` (gestor de dependencias y entorno).
- `git`.
- Opcional: Docker para los servicios de voz y telefonía.

## Puesta en marcha

```bash
git clone https://github.com/Eduardo12Pacheco/agente-llamadas-clinica.git
cd agente-llamadas-clinica
uv sync --locked
uv run clinic-voice version
```

## Flujo de trabajo

1. Cree una rama descriptiva desde `main`.
2. Escriba primero la prueba que falla (RED).
3. Implemente lo mínimo para que pase (GREEN) y refactorice.
4. Ejecute la puerta de calidad completa antes de abrir un pull request.
5. Use mensajes de commit convencionales en inglés, sin atribución de IA.

```bash
make gate
```

La puerta ejecuta `ruff check`, `ruff format --check`, `mypy --strict src`, `lint-imports`,
`uv lock --check` y la suite de pruebas con cobertura mínima del 85 %.

## Arquitectura

- `domain/`: entidades, políticas y valores puros; sin E/S ni frameworks.
- `application/`: casos de uso, grafo de LangGraph y puertos (`Protocol`).
- `adapters/`: LLM, persistencia, audio, telefonía, API y CLI.

La dirección de dependencias se verifica con `import-linter`; `domain` no puede importar
`adapters` ni `application`, y las herramientas GPL de voz están prohibidas dentro del paquete.

## Pruebas

- Las pruebas usan el modelo falso y no acceden a la red; los marcadores `docker`, `audio`,
  `slow`, `hardware`, `e2e` e `integration` separan las suites que necesitan recursos.
- No se debilita, omite ni elimina una prueba para obtener verde.
- Los datos son sintéticos y se generan con la semilla fija del proyecto.

## Documentación

El `README.md` y `docs/` se escriben en español; el código, los identificadores, los commits y
los mensajes de log en inglés. Las cadenas de la interfaz y del agente viven en los archivos de
locale.

## Seguridad

No incluya secretos, claves ni datos personales reales. Para reportar una vulnerabilidad siga
`SECURITY.md`.
