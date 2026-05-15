# Feature Specification: Modernización del Servicio Customer Products Inquiry (SOAP → REST)

**Feature Branch**: `001-soap-customer-products-modernization`
**Created**: 2026-05-15
**Status**: Draft (modo DEMO)

> **Postura DEMO**: este repositorio es un demostrador, no un entorno
> productivo. Donde un spec productivo exigiría números concretos
> (latencias SLA reales, mecanismos de autenticación, capacidad, retención),
> usamos **valores de demo explícitos** marcados como tales. Las decisiones
> productivas reales quedan diferidas y se resolverán por ADR antes de
> cualquier cutover real. Los principios de la constitución (enmascaramiento,
> errores tipados, propagación de correlation-id, TDD) sí aplican como
> intención de diseño que el demo ilustra.

## Clarifications

### Session 2026-05-15

- Q: ¿Qué estrategia de cores backend usa el demo? → A: Mocks deterministas en proceso (in-memory) con fixtures versionados por familia.
- Q: ¿Cómo se comporta el sistema ante fallo parcial de un core? → A: Fan-out paralelo con timeout individual por core y timeout global; cores fallidos/timeouteados se incluyen en Status como PARTIAL_SUCCESS con detalle por core; los demás se devuelven.
- Q: ¿`ProductId` es globalmente único o sólo dentro de un `SourceSystem`? → A: Globalmente único — el agregador garantiza que no aparezcan dos productos con el mismo `ProductId` en la respuesta; si un mismo ID llega de dos cores, se deduplica y se registra advertencia.
- Q: ¿Qué convención de nombres usan los campos JSON del contrato REST? → A: PascalCase verbatim del XSD (`ProductId`, `DocumentType`, `IncludeBalances`). El OpenAPI refleja los mismos nombres que los elementos XSD; la capa anticorrupción sólo convierte formato (XML→JSON), no renombra campos.
- Q: ¿Qué pasa con un producto cuya divisa no coincide con `Currency` del request? → A: Se incluye en `Products[]` con su divisa original; `Currency` es preferencia de presentación, no filtro de exclusión.

**Input**: Modernizar el servicio `CustomerProductsInquiryService` legacy (SOAP/XML
sobre Oracle Service Bus) hacia una arquitectura REST/Lambda. Los contratos
fuente son:

- `legacy-assets/wsdl/CustomerProductsInquiry.wsdl` — port type / mensajes
- `legacy-assets/wsdl/CustomerProductsInquiry_soap.wsdl` — binding y servicio
- `legacy-assets/xsd/CustomerProductsInquirySchema.xsd` — esquema funcional
- `legacy-assets/xsd/common/CommonTypes.xsd` — Header / Status comunes

## Resumen del Servicio Legacy

El servicio expone **una sola operación de negocio**:

| Aspecto | Valor |
|---|---|
| Servicio | `CustomerProductsInquiryService` |
| Port type | `CustomerProductsInquiryPortType` |
| Operación | `getCustomerProductsInquiry` |
| Binding | SOAP 1.1, `document`/`literal`, transport HTTP |
| `soapAction` | `getCustomerProductsInquiry` |
| Endpoint (demo) | `http://localhost:7800/ws/customers/CustomerProductsInquiry` |
| Faults SOAP declarados | **Ninguno** — los errores se reportan vía `HeaderResponse.Status.Code/Description` |
| Headers SOAP de WS-Addressing / WS-Security | **No declarados en el WSDL** — la correlación funcional se transporta en el body como `HeaderRequest.MessageId`; la seguridad real está aplicada por política de OSB no expuesta en el contrato |

**Entrada (`getCustomerProductsInquiryRq`)**:

- `HeaderRequest`: `MessageId`, `Channel`, `RequestDate`, `ConsumerApp?`
- `CustId`: `DocumentType`, `DocumentNumber`
- Filtros opcionales: `CustomerType?`, `ProductTypes[]?`, `ProductStatus?`,
  `IncludePendingActivation?`, `IncludeBalances?`, `Currency?`

**Salida (`getCustomerProductsInquiryRs`)**:

- `HeaderResponse`: `MessageId`, `ResponseDate`, `Status{Code, Description}`
- `Summary?`: `DocumentNumber`, `CustomerName`, `Segment?`, `TotalProducts`, `ByType?`
- `Products[]?`: estructura **plana** que cubre las cinco familias de productos
  bancarios; sólo se rellenan los campos de la familia correspondiente:

| Familia | Campos específicos en `Product_Type` |
|---|---|
| Tarjeta (Card) | `Brand`, `Last4`, `CreditLimit`, `UsedBalance`, `StatementDate`, `LinkedAccount` |
| Cuenta (Account) | `AccountNumber`, `Balance`, `AvailableBalance`, `OverdraftLimit` |
| Crédito (Loan) | `OriginalAmount`, `OutstandingBalance`, `InstallmentsTotal`, `InstallmentsPaid`, `NextDueDate` |
| CDT | `DepositAmount`, `AnnualRate`, `OpenedAt`, `MaturityDate` |
| Lealtad (Miles) | `ProgramName`, `MilesBalance`, `MilesValueCop`, `LinkedCardLast4`, `LastAccrualDate` |

Campos comunes por producto: `ProductType`, `ProductId`, `Status`,
`SourceSystem`, `Currency?`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Canal REST con paridad funcional para consumidores digitales (Priority: P1)

Como **equipo de canal digital (web/móvil)**, quiero consumir la consulta
unificada de productos del cliente mediante un endpoint REST con paridad
funcional respecto al servicio SOAP legacy, para evitar mantener clientes SOAP
en aplicaciones modernas y reducir la latencia de adopción.

**Why this priority**: Es la entrega que justifica el programa de
modernización. Sin paridad funcional, la migración no aporta valor a los
consumidores nuevos.

**Independent Test**: Un consumidor REST nuevo realiza la consulta con un
documento de cliente válido y obtiene el mismo conjunto lógico de productos
(`Summary` + `Products[]`) que devolvería SOAP para la misma entrada
canónica, comprobable mediante un test de paridad lado-a-lado.

**Acceptance Scenarios**:

1. **Given** un cliente identificado por `DocumentType` + `DocumentNumber` que
   tiene productos activos en al menos dos familias (p. ej. tarjeta + cuenta),
   **When** el canal digital invoca la consulta REST sin filtros,
   **Then** recibe un `Summary` con `TotalProducts ≥ 2` y un arreglo `Products`
   cuyas familias coinciden con las devueltas por el SOAP equivalente.
2. **Given** un cliente sin productos activos,
   **When** se invoca la consulta REST,
   **Then** la respuesta tiene `TotalProducts = 0`, `Products` vacío y el
   estado de la respuesta indica éxito (no es un error).
3. **Given** un `DocumentNumber` que no existe en el core,
   **When** se invoca la consulta REST,
   **Then** la respuesta devuelve un error de negocio con código y descripción
   estandarizados (no como excepción HTTP 500), preservando paridad con el
   `Status` del SOAP legacy.

---

### User Story 2 - Compatibilidad SOAP wire-format durante la transición (Priority: P2)

Como **operador de los consumidores SOAP existentes** (canales legacy,
integradores ya en producción), necesito que el endpoint SOAP-equivalente siga
aceptando y devolviendo exactamente el mismo XML que produce el WSDL actual,
para no romper integraciones durante el periodo de transición.

**Why this priority**: La paridad funcional REST (US1) no tiene valor si en el
camino se rompe la línea base productiva. Esta historia es **obligatoria** para
el cutover sin downtime, pero su valor diferencial está subordinado al de US1.

**Independent Test**: El conjunto de pruebas de regresión del consumidor SOAP
actual (mismo payload XML byte-a-byte equivalente lógicamente, mismo
`soapAction`, mismo namespace `http://demo.bank/services/customers/customerproductsinquiry/v1/definitions`)
se ejecuta sin modificación contra la nueva plataforma y pasa al 100%.

**Acceptance Scenarios**:

1. **Given** un consumidor SOAP que envía un `getCustomerProductsInquiryRq`
   válido con `Channel`, `MessageId` y `CustId`,
   **When** lo dirige al endpoint SOAP-compatible de la nueva plataforma,
   **Then** recibe un `getCustomerProductsInquiryRs` en el namespace original,
   con la misma estructura de elementos, mismo orden de `sequence` y mismos
   tipos primitivos declarados en el XSD.
2. **Given** un consumidor SOAP que omite los filtros opcionales,
   **When** invoca el servicio,
   **Then** la respuesta omite los campos opcionales ausentes (no aparecen
   como vacíos), respetando el esquema original.
3. **Given** un consumidor SOAP que envía `MessageId = X`,
   **When** invoca el servicio,
   **Then** el `HeaderResponse.MessageId` de la respuesta también es `X`
   (echo del correlador).

---

### User Story 3 - Filtros y enriquecimiento selectivo (Priority: P3)

Como **consumidor (REST o SOAP)** que necesita afinar la respuesta para un
caso de uso específico (p. ej. mostrar sólo tarjetas activas con balance),
quiero usar los filtros opcionales del contrato — `ProductTypes`,
`ProductStatus`, `IncludePendingActivation`, `IncludeBalances`, `Currency`,
`CustomerType` — y obtener únicamente lo solicitado.

**Why this priority**: Reduce volumetría y latencia para casos de uso
focalizados, pero el MVP funcional (US1 + US2) puede entregarse devolviendo el
conjunto completo y aplicando los filtros en una iteración posterior.

**Independent Test**: Para un cliente con productos en múltiples familias,
una solicitud con `ProductTypes = ["CARD"]` devuelve exclusivamente productos
de familia tarjeta y el `Summary.ByType` refleja el filtro aplicado.

**Acceptance Scenarios**:

1. **Given** `ProductTypes = ["LOAN","CDT"]`,
   **When** se invoca la consulta,
   **Then** `Products[]` contiene únicamente esas dos familias y
   `TotalProducts` cuadra con el conteo filtrado.
2. **Given** `IncludeBalances = false`,
   **When** se invoca la consulta para productos con balance (tarjeta,
   cuenta, crédito, CDT),
   **Then** los campos de saldo monetario (`Balance`, `UsedBalance`,
   `OutstandingBalance`, `DepositAmount`, etc.) se omiten en la respuesta.
3. **Given** `ProductStatus = "ACTIVE"` e `IncludePendingActivation = true`,
   **When** se invoca la consulta,
   **Then** se incluyen también productos en estado de pre-activación
   distintos de `"ACTIVE"`.

---

### User Story 4 - Trazabilidad end-to-end y auditoría regulatoria (Priority: P3)

Como **equipo de operación / auditoría regulatoria**, necesito que cada
consulta — REST o SOAP — sea trazable end-to-end mediante un correlador
único que viaje desde el consumidor hasta el core de origen, para reconstruir
incidentes y satisfacer requisitos de auditoría.

**Why this priority**: Es habilitador de operación productiva y de
cumplimiento regulatorio. No bloquea la salida funcional inicial pero es
mandatorio antes de cutover productivo.

**Independent Test**: Para una invocación con `MessageId = X` (SOAP) o un
header de correlación equivalente (REST), todos los logs y trazas
distribuidas emitidos por la cadena de invocación están etiquetados con `X`
y son recuperables en la herramienta de observabilidad.

**Acceptance Scenarios**:

1. **Given** una consulta REST sin correlador en headers,
   **When** entra al sistema,
   **Then** el sistema genera un correlador único, lo emite en la respuesta y
   lo propaga por toda la cadena.
2. **Given** una consulta SOAP con `MessageId = X`,
   **When** entra al sistema,
   **Then** ese `MessageId` se usa como correlador en logs, trazas y en el
   `HeaderResponse.MessageId` de la respuesta.
3. **Given** una operación completada,
   **When** un auditor busca el correlador,
   **Then** puede recuperar el rastro completo: ingreso, llamada(s) al core
   de productos, transformación, respuesta — todo el ciclo end-to-end.

---

### Edge Cases

- **Cliente sin productos**: respuesta exitosa con `TotalProducts = 0` y
  `Products` ausente; **no** debe generar fault ni 4xx.
- **Cliente inexistente**: error de negocio con código diferenciado de
  "error técnico"; preserva paridad entre SOAP `Status` y respuesta REST.
- **Documento de identidad malformado / `DocumentType` no soportado**:
  validación rechazada con código de error de validación.
- **Timeout del core legacy de productos**: error técnico con código
  diferenciado; correlador propagado para diagnóstico.
- **Familias de productos parciales**: si un core de una familia (p. ej. CDT)
  está caído o excede su timeout individual (800ms demo), los demás cores
  siguen procesándose; la respuesta incluye los productos de los cores sanos
  y registra en `Status` código `PARTIAL_SUCCESS` con el nombre del core
  afectado. Si el timeout global (1500ms demo) expira antes de que ningún
  core responda, se devuelve error técnico `TIMEOUT` — nunca HTTP 500 sin
  contexto.
- **`Currency` solicitada que no coincide con la divisa de un producto**:
  el producto **se incluye** en `Products[]` con su divisa original intacta;
  el campo `Currency` del request es exclusivamente una preferencia de
  presentación para el consumidor — no actúa como filtro de exclusión ni
  dispara conversión monetaria (A3).
- **Datos sensibles en logs**: ninguno de los campos del schema marcados como
  sensibles (`DocumentNumber`, `CustomerName`, `AccountNumber`, `ProductId`,
  `Last4`, `LinkedAccount`, `LinkedCardLast4`, `Brand` + `Last4` combinados,
  fechas de vencimiento como `StatementDate`, `NextDueDate`, `MaturityDate`)
  puede emitirse en texto plano a logs ni a métricas; **siempre enmascarado**.
- **MessageId duplicado**: dos solicitudes con el mismo `MessageId` se tratan
  como solicitudes independientes (no hay idempotencia declarada en el
  contrato); se loguea advertencia y se procesan.
- **`ProductId` duplicado entre cores**: si dos cores distintos retornan un
  producto con el mismo `ProductId` para el mismo cliente, el agregador
  descarta la segunda ocurrencia (según el orden de llegada del fan-out),
  emite una advertencia en logs con el `SourceSystem` descartado (sin exponer
  el `ProductId` en texto plano), e incluye el producto en la respuesta una
  sola vez. Este caso debe cubrirse con un fixture específico de test.

## Requirements *(mandatory)*

### Functional Requirements

**Contrato y paridad funcional**

- **FR-001**: El sistema MUST exponer un endpoint REST que devuelva la misma
  información de productos por cliente que `getCustomerProductsInquiry`
  SOAP, con paridad funcional verificable mediante comparación de resultados
  para el mismo input canónico.
- **FR-002**: El sistema MUST exponer un endpoint SOAP-compatible que acepte
  y devuelva exactamente el wire format XML del WSDL legacy
  (namespace `http://demo.bank/services/customers/customerproductsinquiry/v1/definitions`,
  estilo `document/literal`, `soapAction = getCustomerProductsInquiry`).
- **FR-003**: Ambos endpoints MUST identificar al cliente por la dupla
  (`DocumentType`, `DocumentNumber`) y aceptar los filtros opcionales del
  contrato original: `CustomerType`, `ProductTypes[]`, `ProductStatus`,
  `IncludePendingActivation`, `IncludeBalances`, `Currency`.
- **FR-004**: La respuesta MUST incluir un bloque `Summary` (cuando hay
  cliente identificado) con `DocumentNumber`, `CustomerName`, `Segment?`,
  `TotalProducts`, `ByType?`, y un arreglo `Products[]` de cero o más
  productos.
- **FR-005**: Cada producto en `Products[]` MUST incluir los campos comunes
  (`ProductType`, `ProductId`, `Status`, `SourceSystem`, `Currency?`) y
  únicamente los campos específicos de su familia (Card, Account, Loan, CDT,
  Loyalty/Miles); los demás campos quedan ausentes.

**Manejo de errores y estado**

- **FR-006**: El sistema MUST devolver errores de negocio (cliente inexistente,
  validación fallida) con un código y descripción estandarizados en
  `HeaderResponse.Status` (SOAP) y en la estructura `{ "error", "code" }`
  (REST), nunca como excepción no controlada.
- **FR-007**: El sistema MUST diferenciar errores técnicos (core caído,
  timeout, error interno) de errores de negocio mediante códigos distintos,
  consistentes entre SOAP y REST.
- **FR-008**: El sistema MUST poder responder de forma parcial cuando un
  core de una familia está degradado pero otros responden, marcando la
  degradación explícitamente en el `Status` de la respuesta. El patrón
  obligatorio es **fan-out paralelo**: todos los cores se consultan en
  paralelo; cada core tiene un **timeout individual** (valor de demo: 800ms)
  y existe un **timeout global** de la operación (valor de demo: 1500ms).
  Los cores que respondan a tiempo se incluyen en `Products[]`; los que
  fallen o excedan el timeout se registran en `Status` con código
  `PARTIAL_SUCCESS` e indicación del core afectado. El consumidor siempre
  recibe respuesta (nunca silencio), nunca un error 500 por fallo de un
  core individual.

**Trazabilidad y auditoría**

- **FR-009**: El sistema MUST aceptar un correlador de invocación: del
  cuerpo `HeaderRequest.MessageId` en SOAP, y de un header equivalente en
  REST; si no viene, MUST generarlo y devolverlo en la respuesta.
- **FR-010**: El correlador MUST propagarse a todos los logs, trazas
  distribuidas y llamadas a sistemas dependientes asociados a esa invocación.
- **FR-011**: Toda invocación MUST ser auditable end-to-end durante al menos
  7 años en producción, accesible vía el correlador.

**Seguridad y datos sensibles**

- **FR-012**: El sistema MUST enmascarar en logs, trazas, mensajes de error
  externos y métricas: `DocumentNumber`, `CustomerName`, `AccountNumber`,
  `ProductId`, `Last4`, `LinkedAccount`, `LinkedCardLast4`, todas las fechas
  de vencimiento o estado contable de productos (`StatementDate`,
  `NextDueDate`, `MaturityDate`, `OpenedAt`, `LastAccrualDate`), y cualquier
  saldo monetario asociado.
- **FR-013**: El sistema MUST exigir autenticación para ambos endpoints
  (SOAP-compat y REST). **Demo**: el demostrador acepta una credencial
  estática inyectada por variables de entorno (header `Authorization` para
  REST y `wsse:UsernameToken` para SOAP) sin integración con un IdP real;
  el mecanismo productivo (OAuth2/JWT, mTLS, API key gestionada por
  gateway, o combinación) se define por ADR antes de cualquier cutover
  real y queda fuera del alcance del demo.
- **FR-014**: El sistema MUST aplicar el principio de mínimo privilegio en
  los permisos de la Lambda y sus integraciones (sólo lectura sobre los cores
  de productos consultados).
- **FR-018**: El agregador MUST garantizar que `ProductId` sea único en el
  arreglo `Products[]` de la respuesta. Si dos cores retornan el mismo
  `ProductId`, el sistema MUST descartar la segunda ocurrencia y emitir una
  advertencia en logs (sin exponer el identificador en texto plano).

**Compatibilidad de protocolos**

- **FR-015**: El endpoint SOAP-compatible MUST permanecer disponible durante
  toda la transición; su retiro requiere ADR y plan de cutover comunicado a
  consumidores.
- **FR-016**: Ambos endpoints MUST exponer la misma semántica de filtros
  (`IncludeBalances = false` produce el mismo conjunto de campos en ambos
  formatos, etc.).

**Aseguramiento de paridad**

- **FR-017**: El programa MUST contar con un conjunto de pruebas de paridad
  comparando respuestas SOAP vs REST para la misma entrada canónica,
  ejecutadas en CI sobre fixtures representativas de cada familia de producto.
  La paridad de nombres de campo es directa (PascalCase idéntico en XML y
  JSON per A11); los tests comparan valores, presencia/ausencia de campos y
  recuento de productos — no transformaciones de nombre.

### Key Entities

- **Cliente** (`CustId`): persona identificada por `DocumentType` +
  `DocumentNumber`. Es PII sensible.
- **HeaderRequest**: metadatos de invocación (`MessageId` correlador,
  `Channel`, `RequestDate`, `ConsumerApp?`).
- **HeaderResponse**: metadatos de respuesta (`MessageId` echo,
  `ResponseDate`, `Status{Code, Description}`).
- **Status**: resultado de la operación (éxito, error de negocio, error
  técnico, degradación parcial).
- **Summary**: resumen del cliente y conteo de productos (`CustomerName` es
  PII).
- **Product**: producto financiero de una de las cinco familias (Card,
  Account, Loan, CDT, Miles) con campos comunes + campos de familia. Los
  identificadores (`ProductId`, `AccountNumber`, `Last4`, `LinkedAccount`)
  y fechas contables son sensibles. `ProductId` es **globalmente único**
  en toda la respuesta — el agregador garantiza que no existan dos productos
  con el mismo `ProductId` en el arreglo `Products[]`; si dos cores retornan
  el mismo `ProductId`, la segunda ocurrencia se descarta y se emite una
  advertencia en logs (dato enmascarado).
- **Filtros**: criterios opcionales de selección (`ProductTypes`,
  `ProductStatus`, `IncludePendingActivation`, `IncludeBalances`, `Currency`,
  `CustomerType`).
- **Correlador**: identificador único de extremo a extremo (`MessageId`
  SOAP o equivalente REST) para auditoría y observabilidad.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% de las pruebas de paridad SOAP↔REST pasan en CI para las
  cinco familias de productos (Card, Account, Loan, CDT, Miles) usando
  fixtures representativas, antes del primer despliegue productivo.
- **SC-002**: Los consumidores SOAP existentes en producción continúan
  operando contra la nueva plataforma sin ningún cambio en su cliente
  durante toda la transición (cero incidentes funcionales atribuibles a
  cambio de wire format).
- **SC-003**: La latencia P95 de la nueva plataforma no excede el SLA
  heredado del servicio legacy. **Demo**: como umbral ilustrativo del
  demostrador, P95 ≤ 2s y P99 ≤ 4s medidos contra mocks locales de los
  cores; estos valores **no** son SLA productivos. Los SLA reales
  (latencia, throughput sostenido/pico, disponibilidad mensual) se
  establecen por ADR — informado por una medición de baseline del servicio
  legacy en producción — antes de cualquier cutover real.
- **SC-004**: 100% de las invocaciones — REST y SOAP — son trazables
  end-to-end por correlador en la herramienta de observabilidad dentro de
  los 30 segundos posteriores a la respuesta.
- **SC-005**: Cero datos sensibles del listado de FR-012 aparecen en texto
  plano en logs, trazas o métricas durante las pruebas pre-productivas
  (validado por escaneo automatizado + revisión manual de muestreo).
- **SC-006**: La nueva plataforma soporta el volumen pico observado del
  servicio legacy sin degradación, medido durante una ventana de pruebas
  de carga representativa antes del cutover.
- **SC-007**: El tiempo de adopción del endpoint REST por un consumidor
  nuevo (mobile / web) no excede 5 días-persona desde la entrega del
  contrato OpenAPI hasta una integración funcional en ambiente de pruebas.

## Dependencies & Integrations

**Sistemas core inferidos** (por la presencia del campo `SourceSystem` y las
familias de producto):

- **Core de Cuentas**: fuente de productos de familia `Account` (saldo,
  saldo disponible, overdraft).
- **Core de Tarjetas**: fuente de productos de familia `Card` (límite,
  saldo utilizado, fecha de extracto, cuenta vinculada).
- **Core de Crédito**: fuente de productos de familia `Loan` (monto
  original, saldo, cuotas, próxima fecha de pago).
- **Core de Inversión / CDT**: fuente de productos de familia `CDT` (monto
  depositado, tasa, fechas de apertura y vencimiento).
- **Programa de Lealtad / Millas**: fuente de productos de familia
  `Miles` (saldo de millas, valoración, tarjeta vinculada).
- **Servicio de identificación de cliente**: para resolver
  (`DocumentType`, `DocumentNumber`) → `CustomerName`, `Segment`.

**Plataformas heredadas a desacoplar**:

- **Oracle Service Bus (OSB)**: capa de orquestación que actualmente expone
  el endpoint SOAP. La nueva arquitectura debe poder absorber su rol o
  convivir con él durante la transición vía la capa anticorrupción
  declarada en la constitución (Principio I).

**Estrategia de cores en el demo** (resuelto en clarificaciones, sesión
2026-05-15): los seis cores listados arriba se materializan como **mocks
deterministas en proceso (in-memory)** con fixtures versionados por familia
de producto (`Card`, `Account`, `Loan`, `CDT`, `Miles`) y por servicio de
identificación. Implicaciones:

- La capa Data define las **interfaces** de cliente por core (según
  Principio I), y la implementación cargada en el demo lee los fixtures;
  no hay conectividad de red ni credenciales reales.
- Los fixtures viven versionados dentro del repositorio y son la fuente de
  verdad para los tests de paridad SOAP↔REST (FR-017, SC-001).
- Sustituir las implementaciones in-memory por adaptadores reales debe
  hacerse **sin tocar Domain**; ése es el criterio de aceptación de la
  intercambiabilidad declarada en la constitución.

**Consumidores conocidos del contrato SOAP** (a confirmar con stakeholders):
canales web/móvil legacy, integradores externos, herramientas internas de
operación. Se asume al menos un consumidor en producción que justifica la
preservación del wire format.

## Modernization Scope & Priorities

**Operaciones en alcance** (este WSDL):

- `getCustomerProductsInquiry` — **única operación** del servicio
  analizado. Es la operación de modernización completa de este alcance.

**Criterios de priorización** (aplicados a esta operación contra el portafolio
general; sirven de referencia para futuras especificaciones):

| Criterio | Estado para esta operación |
|---|---|
| Criticidad de negocio | **Alta** — habilita visión 360 del cliente en canales digitales |
| Volumetría estimada | **Alto** (típico read-heavy de visualización) — pendiente confirmación con métricas reales |
| Acoplamiento con el legacy | **Alto** — agrega múltiples cores; la capa anticorrupción es esencial |
| Sensibilidad de datos | **Alta** — PII + datos de producto financiero |

## Non-Functional Requirements (heredados)

- **Compatibilidad de protocolo**: el wire format SOAP del WSDL existente se
  preserva intacto durante toda la transición (FR-002, FR-015).
- **Seguridad**: enmascaramiento de datos sensibles en todos los canales
  observables (FR-012); autenticación obligatoria (FR-013); mínimo
  privilegio (FR-014); TLS en comunicaciones.
- **Observabilidad**: correlación end-to-end (FR-009, FR-010); auditoría
  durante mínimo 7 años (FR-011).
- **Disponibilidad / latencia / throughput**: heredados del servicio
  legacy. Ver SC-003 — los números concretos requieren clarificación con
  stakeholders y serán validados en `/speckit-clarify`.
- **Volumetría**: la nueva plataforma debe absorber el pico histórico del
  legacy (SC-006); el valor concreto se confirma en clarificación.
- **Auditabilidad regulatoria**: retención 7 años productivos.

## Assumptions

Las siguientes suposiciones se derivan del WSDL/XSD y de la práctica común
del dominio bancario cuando el contrato es silente; serán confirmadas
durante `/speckit-clarify` o `/speckit-plan`:

- **A1**: Sólo existe **una** operación de negocio en este servicio
  (`getCustomerProductsInquiry`). Cualquier otra operación pertenece a otro
  WSDL fuera de este alcance.
- **A2**: El servicio es **read-only** (consulta); no muta estado en los
  cores de productos.
- **A3**: La semántica del campo `Currency` en la solicitud es **preferencia
  de visualización**, no de conversión monetaria ni filtro de exclusión. Los
  importes se devuelven en la divisa original de cada producto; productos en
  divisas distintas a la solicitada se incluyen igualmente en `Products[]`.
- **A4**: La paridad funcional se mide **a nivel de información de negocio**
  (mismo conjunto de productos y mismos valores), no a nivel byte de XML
  (REST no necesita reproducir bytes del XML; sólo el endpoint SOAP-compat
  sí).
- **A5**: El `MessageId` legacy del body (`HeaderRequest.MessageId`) actúa
  como correlador funcional aunque el WSDL no declare headers SOAP de
  WS-Addressing. La constitución (Principio IV) confirma usar este
  identificador como `correlationId`.
- **A6**: Los faults SOAP no declarados implican que **todos los errores**
  (negocio y técnicos) se devuelven en HTTP 200 con `Status` distinto de
  éxito (patrón habitual en OSB). El nuevo endpoint SOAP-compat preservará
  este patrón; el endpoint REST usará códigos HTTP estandarizados según el
  Principio II de la constitución.
- **A7**: El campo `SourceSystem` indica el core de origen del producto y
  se preserva en la respuesta REST como atributo de cada producto.
- **A8**: Los cinco tipos de familia (Card, Account, Loan, CDT, Miles) son
  los únicos soportados; cualquier nueva familia requerirá ampliar el
  contrato y disparará una nueva versión.
- **A9**: La seguridad real del servicio legacy hoy está aplicada por
  política de OSB (no declarada en el WSDL). El nuevo endpoint SOAP-compat
  debe replicar ese control. **Demo**: el demostrador no enforce el
  mecanismo legacy real (WS-Security, mTLS, API Gateway corporativo); sólo
  ilustra el wire format SOAP. La paridad de control de acceso productivo
  se define por ADR junto con FR-013 antes del cutover real.
- **A10**: La política de versionado del contrato sigue el namespace
  `v1/...`; cambios incompatibles disparan `v2`.
- **A11**: Los nombres de campo del contrato REST JSON usan **PascalCase
  verbatim del XSD** (`ProductId`, `DocumentType`, `IncludeBalances`,
  `CustId`, etc.). El OpenAPI 3.1 refleja exactamente los mismos nombres que
  los elementos XSD; la capa anticorrupción convierte únicamente el formato
  (XML → JSON), no los nombres. Esto simplifica los tests de paridad
  SOAP↔REST (los campos son idénticos) y evita dos niveles de mapeo.

## Out of Scope (de esta especificación)

- Otras operaciones bancarias no presentes en este WSDL
  (`CustomerProductsInquiry`).
- Mutación de productos (apertura, cierre, modificación) — esta es una
  operación de consulta.
- Conversión de divisas: `Currency` es preferencia de visualización (A3),
  no conversión.
- Decisión final de plataforma cloud, runtime, lenguaje y motor de BD: son
  detalles de implementación que se resuelven en `/speckit-plan`.
- Migración de consumidores SOAP a REST: queda fuera; se entrega el
  endpoint REST y se mantiene SOAP-compat. El plan de retiro del SOAP se
  define como ADR aparte.
