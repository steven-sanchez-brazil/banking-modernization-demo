<!--
SYNC IMPACT REPORT
==================
Version change: 1.0.0 → 1.1.0
Rationale: MINOR bump per the constitution's own versioning policy — adds a
new non-negotiable principle (Test-Driven Development) without modifying or
removing existing principles. The Definition of Done gains a TDD gate and the
plan-template Constitution Check gains a matching item.

Modified principles:
- None renamed or redefined.
- VI. Disciplina de Testing: minor wording cross-link added to point at VIII;
  no semantic change to its own rules.

Added principles:
- VIII. Test-Driven Development (NON-NEGOTIABLE)

Added sections:
- None at the section level; Definition of Done gains one checkbox.

Removed sections:
- None.

Templates requiring updates:
- ✅ .specify/templates/plan-template.md — Constitution Check gains a TDD
  gate (Red → Green → Refactor verified for Domain and contract work).
- ✅ .specify/templates/spec-template.md — No changes required (TDD is a
  workflow rule enforced at planning/implementation, not at spec time).
- ✅ .specify/templates/tasks-template.md — No changes required (the
  template already documents "Write these tests FIRST, ensure they FAIL
  before implementation" inside each user story phase, which encodes TDD).

Follow-up TODOs:
- None.
-->

# Banco Modernization Constitution

Este documento gobierna la modernización de servicios bancarios legacy
(SOAP/OSB) hacia una arquitectura REST/Lambda. Sus principios son
**no-negociables** salvo desviación documentada vía ADR (ver Governance).

## Core Principles

### I. Clean Architecture y Desacoplamiento Estricto

La arquitectura **DEBE** organizarse en tres capas con dependencias
unidireccionales hacia el dominio:

- **Presentation**: handlers, controllers, entry points (Lambda handlers,
  adaptadores HTTP). No contiene lógica de negocio.
- **Domain**: lógica de negocio pura. **NO** depende de frameworks, SDKs,
  motor de BD ni infraestructura. Define las **interfaces** que la capa Data
  implementa (Dependency Inversion).
- **Data**: integración con BD, APIs externas y SDKs. Implementa las
  interfaces declaradas por Domain.

Reglas no-negociables:

- Las Lambdas **NO** dependen directamente del motor de BD: la capa Data
  oculta el motor concreto detrás de interfaces. El motor productivo debe ser
  intercambiable sin tocar Domain.
- **OBLIGATORIA** una capa anticorrupción entre la nueva arquitectura y el
  core legacy SOAP/OSB; los modelos legacy no se filtran al dominio.
- Aplican SOLID, DRY, KISS y YAGNI: una sola responsabilidad por componente,
  abierto a extensión / cerrado a modificación, sin duplicación, sin
  funcionalidad especulativa.
- Código **auto-documentado** con nombres descriptivos; los comentarios solo
  explican el "por qué" cuando no es obvio.

**Rationale**: La intercambiabilidad del motor de persistencia y el
aislamiento del core legacy son requisitos de programa, no preferencias
estilísticas. Sin Clean Architecture estricta, la migración incremental se
vuelve imposible y el legado contamina el nuevo dominio.

### II. Manejo de Errores Tipado y Determinista

- **PROHIBIDO** usar excepciones para control de flujo.
- Las excepciones se capturan **en la capa Data** y se convierten en
  resultados tipados (success/failure) que Domain y Presentation propagan
  explícitamente.
- Las respuestas HTTP **DEBEN** usar los códigos estandarizados: `200`,
  `400`, `401`, `403`, `404`, `500`. Cualquier otro código requiere ADR.
- La estructura de error de respuesta **DEBE** ser exactamente:
  `{ "error": "descripción", "code": "ERROR_CODE" }`.

**Rationale**: Resultados tipados eliminan flujos ocultos, permiten
exhaustividad en compiladores/linters y producen contratos HTTP
predecibles para consumidores legacy y nuevos.

### III. Seguridad Bancaria por Defecto (NON-NEGOTIABLE)

Datos sensibles que **NUNCA** se loguean, exponen en respuestas externas ni
persisten en texto plano fuera del almacén autorizado:

- Contraseñas y tokens (de sesión, OAuth, API keys).
- Números de producto: tarjetas, cuentas, créditos.
- Datos demográficos del cliente (nombre completo, documento, dirección).
- Fechas de vencimiento de productos financieros.
- Correos electrónicos y números de teléfono.

Reglas obligatorias:

- **Enmascaramiento obligatorio** en logs para cualquier dato anterior.
- Configuración **siempre** por variables de entorno; **prohibido** incluir
  credenciales, secretos o endpoints sensibles en el código fuente o en VCS.
- **TLS obligatorio** en todas las comunicaciones (objetivo productivo).
- **Principio de mínimo privilegio** para IAM, roles de Lambda y accesos a
  BD: solo los permisos estrictamente necesarios.

**Rationale**: Estos controles son requisitos regulatorios bancarios; una
fuga por log es incidente reportable. Tratar la seguridad como default y
no como feature evita rework y exposiciones.

### IV. Observabilidad y Trazabilidad Regulatoria

- Logs **estructurados en JSON** con campos obligatorios en cada entrada:
  `correlationId`, `timestamp` (ISO-8601), `level`, `message`, `service`.
- Niveles permitidos: `ERROR`, `WARN`, `INFO`, `DEBUG`.
- El **correlation-id se propaga** desde el header SOAP `MessageID` de
  WS-Addressing a través de toda la cadena de invocación (gateway → Lambda
  → integraciones → core legacy). Si entra una request sin `MessageID`,
  Presentation **DEBE** generar uno y registrarlo.
- Trazabilidad distribuida con **OpenTelemetry**; el exportador local es a
  consola, el productivo es definido por entorno.
- Toda operación financiera debe ser **auditable end-to-end** vía
  correlation-id.
- Retención de logs y trazas **conforme a normativa bancaria**: mínimo
  **7 años** en producción.

**Rationale**: La trazabilidad end-to-end con correlation-id propagado es
condición de auditoría regulatoria y de operación: sin ella, los
incidentes en producción se vuelven incontestables.

### V. Calidad de Código Validable

Métricas mínimas verificables por CI (todas obligatorias para merge):

- **Cobertura de tests ≥ 80%**.
- **Líneas por archivo**: máximo 500 (objetivo 200-300).
- **Líneas por función**: máximo 30 (objetivo < 20).
- **Complejidad ciclomática**: máximo 15 (objetivo < 10).
- **Duplicación de código**: máximo 5% (objetivo < 3%).

Cualquier excepción **DEBE** registrarse como ADR antes del merge.

**Rationale**: Métricas duras eliminan el debate subjetivo en code review
y aseguran mantenibilidad sostenida en código que vivirá décadas en
banca.

### VI. Disciplina de Testing

- **Tests unitarios obligatorios** para toda la lógica de negocio en Domain.
- **Tests de integración obligatorios** para cada servicio externo (BD,
  APIs, core legacy).
- **Mocking** de dependencias externas en tests unitarios; los tests de
  integración usan dobles o entornos sandbox controlados.
- Los tests se organizan como **mirror** del código fuente (estructura de
  carpetas espejo).

**Rationale**: La cobertura sin disciplina es métrica vacía. Tests
unitarios contra Domain garantizan que la lógica bancaria es estable; los
tests de integración protegen los límites del sistema, donde los
incidentes realmente ocurren. El _cuándo_ se escriben esos tests lo
gobierna el Principio VIII (TDD).

### VII. Documentación Viva

- **Swagger / OpenAPI 3.1 obligatorio** para todas las APIs expuestas; el
  contrato es la fuente de verdad y se valida en CI.
- **README por repositorio** que incluye: propósito, setup local,
  ejecución, despliegue.
- Código **auto-documentado**; comentarios solo cuando el "por qué" no es
  obvio del nombre o estructura.

**Rationale**: En modernización legacy, el contrato OpenAPI es el único
artefacto que sobrevive a los cambios de implementación. Sin documentación
viva, la nueva arquitectura se vuelve otra caja negra.

### VIII. Test-Driven Development (NON-NEGOTIABLE)

Para toda lógica de negocio en Domain y para todo contrato HTTP expuesto
(OpenAPI), el desarrollo **DEBE** seguir el ciclo **Red → Green → Refactor**:

1. **Red**: escribir primero el test que describe el comportamiento esperado;
   ejecutar y confirmar que **falla** por la razón correcta (no por error de
   compilación trivial ni por test mal formado).
2. **Green**: implementar el **mínimo** código necesario para que el test
   pase. Está **prohibido** sobreimplementar funcionalidad no cubierta por
   un test (refuerza YAGNI del Principio I).
3. **Refactor**: con la suite en verde, mejorar diseño, eliminar duplicación
   y respetar los límites de tamaño/complejidad del Principio V. La suite
   **DEBE** seguir verde después del refactor.

Aplicación obligatoria:

- **Reglas de negocio en Domain**: TDD obligatorio sin excepción.
- **Endpoints expuestos**: tests de contrato (contract tests contra el
  esquema OpenAPI) escritos **antes** del handler.
- **Adaptadores en Data**: tests de integración escritos antes del
  adaptador concreto cuando el comportamiento es no-trivial (mapeos,
  manejo de errores del SDK, traducción anticorrupción). Cableado puro
  (boilerplate generado, wiring de DI) queda exento.

Cada PR **DEBE** poder demostrar el ciclo (por ejemplo, vía historial de
commits o evidencia explícita en la descripción) cuando incluye lógica de
Domain o nuevos endpoints. Cualquier desviación requiere **ADR**.

**Rationale**: TDD no es preferencia estilística sino mecanismo de control
en código bancario: convierte cada regla de negocio en un contrato
ejecutable antes de existir, fuerza diseños testeables (que se alinean con
Clean Architecture del Principio I) y previene la deuda silenciosa de
"tests añadidos al final" que infla cobertura sin verificar comportamiento.

## Estándares Adicionales

**Clasificación y manejo de datos sensibles**: la lista de datos sensibles
del Principio III es vinculante en logs, respuestas HTTP, mensajes de error,
trazas OpenTelemetry, métricas, dumps de debugging y cualquier otro canal
observable. Si un campo no figura explícitamente pero pertenece a la misma
naturaleza (PII, credenciales, datos de producto financiero), se trata como
sensible por defecto.

**Cumplimiento regulatorio**: la retención mínima de 7 años aplica a logs,
trazas y registros de auditoría productivos. Los entornos no productivos
pueden tener retenciones menores pero **DEBEN** documentarlo.

**Infraestructura**: TLS extremo a extremo en producción; mTLS entre la
nueva arquitectura y el core legacy cuando la red atravesada no sea de
confianza. Configuración por variables de entorno gestionadas por un
secrets manager; nunca en el repositorio.

**Compatibilidad con el legacy**: la capa anticorrupción del Principio I
es el único punto autorizado para traducir entre modelos legacy SOAP/OSB
y el dominio nuevo. Domain **NO** importa tipos generados desde WSDL.

## Flujo de Desarrollo y Definition of Done

Toda PR **DEBE** satisfacer la siguiente Definition of Done antes del
merge. CI valida lo automatizable; el reviewer valida lo restante:

- [ ] Cumple SOLID, DRY, KISS, YAGNI.
- [ ] Estructura de capas correcta (Presentation / Domain / Data).
- [ ] Cobertura de tests ≥ 80% y tests pasando.
- [ ] **TDD aplicado** para lógica de Domain y contratos expuestos
      (Red → Green → Refactor evidenciable en commits o descripción de PR).
- [ ] Logs estructurados sin datos sensibles (verificado en revisión y por
      linter de logging).
- [ ] Correlation-id propagado desde Presentation hasta integraciones.
- [ ] Swagger / OpenAPI actualizado si cambia algún contrato expuesto.
- [ ] Configuración por variables de entorno; cero secretos en el diff.
- [ ] ADR creado si hay cualquier desviación de los principios.

Las revisiones de código **DEBEN** rechazar PRs que no cumplan esta lista
incluso si el CI da verde, salvo desviación con ADR aprobado.

## Governance

Esta constitución **supersede** cualquier práctica informal previa. Su
cumplimiento es verificado en cada PR y en cada planificación arquitectural
(`/speckit-plan`).

**Proceso de enmienda**:

1. Quien propone la enmienda redacta un ADR (Architecture Decision Record)
   con: contexto, alternativas consideradas, decisión propuesta,
   consecuencias.
2. El ADR se acompaña de la propuesta de cambio a esta constitución y al
   bump de versión asociado.
3. La enmienda requiere aprobación explícita de los responsables del
   programa de modernización antes del merge.

**Política de versionado** (semántica para la constitución):

- **MAJOR**: eliminación o redefinición incompatible de un principio o
  sección governance.
- **MINOR**: incorporación de un nuevo principio o expansión material de
  guía existente.
- **PATCH**: aclaraciones, redacción, correcciones no semánticas.

**Revisión de cumplimiento**:

- Toda PR pasa por la Definition of Done de la sección anterior.
- Toda desviación de un principio requiere ADR enlazado en la descripción
  de la PR.
- Las plantillas en `.specify/templates/` se mantienen sincronizadas con
  esta constitución; cualquier cambio aquí dispara revisión de plantillas
  como parte del mismo ADR.

**Version**: 1.1.0 | **Ratified**: 2026-05-15 | **Last Amended**: 2026-05-15
