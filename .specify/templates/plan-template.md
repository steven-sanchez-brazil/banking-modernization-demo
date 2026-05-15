# Implementation Plan: [FEATURE]

**Branch**: `[###-feature-name]` | **Date**: [DATE] | **Spec**: [link]
**Input**: Feature specification from `/specs/[###-feature-name]/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command. See `.specify/templates/plan-template.md` for the execution workflow.

## Summary

[Extract from feature spec: primary requirement + technical approach from research]

## Technical Context

<!--
  ACTION REQUIRED: Replace the content in this section with the technical details
  for the project. The structure here is presented in advisory capacity to guide
  the iteration process.
-->

**Language/Version**: [e.g., Python 3.11, Swift 5.9, Rust 1.75 or NEEDS CLARIFICATION]  
**Primary Dependencies**: [e.g., FastAPI, UIKit, LLVM or NEEDS CLARIFICATION]  
**Storage**: [if applicable, e.g., PostgreSQL, CoreData, files or N/A]  
**Testing**: [e.g., pytest, XCTest, cargo test or NEEDS CLARIFICATION]  
**Target Platform**: [e.g., Linux server, iOS 15+, WASM or NEEDS CLARIFICATION]
**Project Type**: [e.g., library/cli/web-service/mobile-app/compiler/desktop-app or NEEDS CLARIFICATION]  
**Performance Goals**: [domain-specific, e.g., 1000 req/s, 10k lines/sec, 60 fps or NEEDS CLARIFICATION]  
**Constraints**: [domain-specific, e.g., <200ms p95, <100MB memory, offline-capable or NEEDS CLARIFICATION]  
**Scale/Scope**: [domain-specific, e.g., 10k users, 1M LOC, 50 screens or NEEDS CLARIFICATION]

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Validate the plan against `.specify/memory/constitution.md` v1.1.0. Mark each
gate PASS / FAIL / N/A and link the evidence (file, ADR) in the plan:

- [ ] **I. Clean Architecture**: Capas Presentation / Domain / Data
      identificadas. Domain no depende de framework, SDK ni motor de BD.
      Capa anticorrupción presente si hay integración con core legacy
      SOAP/OSB.
- [ ] **II. Errores tipados**: No se planifican excepciones para flujo;
      resultados tipados desde la capa Data. Códigos HTTP restringidos a
      200/400/401/403/404/500 con la estructura `{ "error", "code" }`.
- [ ] **III. Seguridad bancaria**: Ningún dato sensible (contraseñas,
      tokens, números de producto, datos demográficos, fechas de
      vencimiento, correos, teléfonos) en logs o respuestas. Configuración
      por variables de entorno. TLS en comunicaciones.
- [ ] **IV. Observabilidad**: Logs JSON con `correlationId`, `timestamp`,
      `level`, `message`, `service`. `MessageID` de WS-Addressing propagado
      como correlation-id. OpenTelemetry instrumentado.
- [ ] **V. Calidad de código**: Plan contempla cobertura ≥ 80%, límites de
      líneas (archivo ≤ 500, función ≤ 30), complejidad ≤ 15, duplicación
      ≤ 5%.
- [ ] **VI. Testing**: Tests unitarios para Domain, integración para
      servicios externos, mocking de dependencias, estructura mirror.
- [ ] **VII. Documentación**: OpenAPI 3.1 actualizado para cada API
      expuesta; README de repositorio cubre propósito / setup / ejecución
      / despliegue.
- [ ] **VIII. TDD**: El plan describe explícitamente el orden Red → Green
      → Refactor para la lógica de Domain y para los contratos HTTP
      expuestos (tests de contrato escritos antes de los handlers). Tareas
      generadas por `/speckit-tasks` colocan los tests antes de la
      implementación correspondiente.

Cualquier FAIL requiere ADR registrado en `Complexity Tracking` con
justificación, alternativas y consecuencias.

## Project Structure

### Documentation (this feature)

```text
specs/[###-feature]/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/           # Phase 1 output (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)
<!--
  ACTION REQUIRED: Replace the placeholder tree below with the concrete layout
  for this feature. Delete unused options and expand the chosen structure with
  real paths (e.g., apps/admin, packages/something). The delivered plan must
  not include Option labels.
-->

```text
# [REMOVE IF UNUSED] Option 1: Single project (DEFAULT)
src/
├── models/
├── services/
├── cli/
└── lib/

tests/
├── contract/
├── integration/
└── unit/

# [REMOVE IF UNUSED] Option 2: Web application (when "frontend" + "backend" detected)
backend/
├── src/
│   ├── models/
│   ├── services/
│   └── api/
└── tests/

frontend/
├── src/
│   ├── components/
│   ├── pages/
│   └── services/
└── tests/

# [REMOVE IF UNUSED] Option 3: Mobile + API (when "iOS/Android" detected)
api/
└── [same as backend above]

ios/ or android/
└── [platform-specific structure: feature modules, UI flows, platform tests]
```

**Structure Decision**: [Document the selected structure and reference the real
directories captured above]

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| [e.g., 4th project] | [current need] | [why 3 projects insufficient] |
| [e.g., Repository pattern] | [specific problem] | [why direct DB access insufficient] |
