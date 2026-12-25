# ADR-0004: Estrategia de ramas

* **Estado:** Aceptado
* **Fecha:** 2026-12-25

## Contexto

Una sola desarrolladora, CI en cada cambio. Se necesita un flujo que deje evidencia revisable de cada cambio (PR con la CI en verde) sin burocracia innecesaria. Es la misma decisión que en Rinde, donde funcionó.

## Opciones consideradas

### Opción A: GitHub Flow (`main` más ramas cortas integradas por PR)
* Pros: una sola rama permanente; cada cambio queda en un PR con la CI en verde; historial lineal fácil de auditar.
* Contras: `main` tiene que estar siempre en condiciones; el trabajo grande se parte en PR chicos.

### Opción B: Git Flow (`main`, `develop`, `release/*`, `hotfix/*`, `feature/*`)
* Pros: útil para software con varias versiones mantenidas en paralelo.
* Contras: ramas de larga vida e integraciones tardías. Su propio autor recomendó en 2020 un flujo más simple para entrega continua.

### Opción C: commits directos a `main`
* Pros: sin ramas.
* Contras: la CI corre después de integrar y no queda registro de revisión.

## Decisión

Opción A, con esta convención de nombres:

```
<tipo>/<número de issue opcional>-<descripción-en-kebab-case>
```

| Prefijo | Uso | Tipo de commit habitual |
|---|---|---|
| `funcionalidad/` | funcionalidad nueva | `feat` |
| `correccion/` | corrección de un error | `fix` |
| `refactor/` | cambio interno sin cambio de comportamiento | `refactor` |
| `rendimiento/` | mejora de rendimiento | `perf` |
| `pruebas/` | solo tests | `test` |
| `documentacion/` | solo documentación | `docs` |
| `ci/` | pipeline e integración continua | `ci` |
| `mantenimiento/` | dependencias, build, tareas varias | `build`, `chore` |

Reglas:

* Nombres en español, **sin tildes ni ñ**: las ramas viajan en URLs y herramientas que no siempre manejan Unicode. Las tildes sí van en commits y PR.
* Solo minúsculas, números y guiones; máximo 60 caracteres.
* Integración solo por rebase, para conservar los commits atómicos con historial lineal.
* Las ramas de Dependabot quedan exentas, y sus commits se eximen de la convención de mensajes por autor.

Excepción inicial: los commits de base del repositorio, anteriores a su publicación en GitHub, van directo a `main`, porque todavía no hay remoto ni CI que los reciba.

Cumplimiento automático: hook local `pre-push` y job de CI `Nombre de rama` con el mismo script (`scripts/check-branch-name.sh`).

## Consecuencias

* Positivas: cada cambio en `main` tiene un PR con la CI en verde; historial lineal con commits atómicos.
* Negativas / costos aceptados: hasta los cambios mínimos requieren rama y PR.

## Referencias

* Vincent Driessen, "A successful Git branching model", nota de reflexión de marzo de 2020.
* GitHub Docs, "GitHub flow".
