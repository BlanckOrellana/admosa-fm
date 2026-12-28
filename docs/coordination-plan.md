# Plan de coordinación de ADMOSA

Este plan describe cómo un equipo de cuatro personas (dos desarrolladores backend, un desarrollador frontend y un analista de QA) entrega y evoluciona la plataforma ADMOSA de gestión segura de archivos. Las estimaciones son puntos de planificación/esfuerzo relativo, no compromisos. El repositorio implementado ya refleja este plan; el despliegue de demostración en AWS y la canalización CI/CD se verificaron el 28 de diciembre de 2026. Las tareas de aceptación que permanecen abiertas (lista manual completa de roles y capturas públicas opcionales) están marcadas explícitamente. Consulte el [manual técnico](technical-manual.md), la [guía de operaciones](operations.md) y el [manual de usuario](user-manual.md).

## 1. Equipo, cadencia y supuestos de entrega

| Rol | Responsabilidades principales |
|---|---|
| Desarrollador backend A (BE-A) | Cuentas/autenticación, servicio de autorización, administración de usuarios/áreas, modelo de auditoría/inmutabilidad |
| Desarrollador backend B (BE-B) | Documentos/carga/descarga/eliminación, adaptador de almacenamiento, integración de auditoría, scripts de despliegue y soporte de CI |
| Desarrollador frontend (FE) | Plantillas, interacciones HTMX/Bootstrap, formularios/accesibilidad, páginas de error; más adelante capturas de pantalla y verificación de UI del manual |
| Analista de QA (QA) | Estrategia de pruebas, casos de aceptación/matriz de roles, verificación de integración/E2E, puerta de liberación, seguimiento de defectos |
| Compartido | Arquitectura, revisión de seguridad, Terraform, CI/CD, documentación, preparación de la revisión en vivo |

Cadencia: sprints de dos semanas, planificación/refinamiento de sprint, sincronización diaria de bloqueadores de 15 minutos, demostración y retrospectiva a mitad y al final del sprint. Definición de preparado: rol/alcance claro, criterios de aceptación, dependencia/contrato de API, datos de prueba e impacto de seguridad identificados. El supuesto es un backlog de producto compartido y ramas cortas basadas en tronco. Un calendario de evaluación comprimido debe preservar las puertas de seguridad/pruebas/documentación incluso si se completan menos historias por sprint.

## 2. Backlog por sprint de dos semanas

El esfuerzo total estimado es de aproximadamente 160–170 puntos distribuidos en cinco sprints de dos semanas (alrededor de 10 semanas), con el último sprint dedicado al endurecimiento de la entrega y un margen de reserva. Las dependencias y el trabajo paralelo se indican a continuación. Las historias se pueden dividir, pero los criterios de aceptación siguen siendo obligatorios.

### Sprint 1 — Base, identidad y modelo de datos (est. 35 pts)

| ID | Historia de usuario | Criterios de aceptación | Est. | Responsable / dependencia |
|---|---|---|---:|---|
| US-01 | Como desarrollador, necesito un proyecto Django ejecutable con dependencias fijadas y convenciones de repositorio | El proyecto inicia con paquetes Python/Django/PostgreSQL fijados; configuración dividida en base/local/test/production; configuración basada en variables de entorno; las migraciones se ejecutan; existe README/instalación local; convenciones de rama/commit/PR documentadas | 5 | BE-A; habilita todo lo demás |
| US-02 | Como usuario, necesito iniciar y cerrar sesión de forma segura con correo electrónico y contraseña | Modelo de usuario con correo electrónico personalizado; hash Argon2id; pantallas de inicio/cierre de sesión; errores de autenticación genéricos; intentos fallidos limitados (5/15 min por correo+IP con Retry-After); cookies Secure/HttpOnly/SameSite en producción; rotación de sesión/antigüedad de 8 h; usuarios deshabilitados rechazados de inmediato; enlaces de auditoría de autenticación presentes | 8 | BE-A; depende de US-01; plantilla de inicio de sesión FE en paralelo |
| US-03 | Como desarrollador, necesito el esquema y las restricciones de rol/área/archivo/auditoría | Modelos/migraciones para Rol, Área, Usuario, ManagerArea, FileRecord, AuditEvent; correo electrónico/nombre de área únicos sin distinguir mayúsculas; restricciones de rol/área y correo electrónico; restricciones de UUID/clave opaca/tamaño/tipo/eliminación de archivos; índices; los roles administrativos no tienen área principal; migraciones limpias | 8 | BE-A; depende de US-01; revisión de fixtures por FE/QA |
| US-04 | Como usuario, necesito la estructura de la aplicación y navegación según el rol | Base Bootstrap/HTMX, navegación responsiva, mensajes, plantillas 403/404/500, renderizado de formularios/errores, conceptos básicos de accesibilidad; la navegación oculta acciones no disponibles; las plantillas no son la frontera de seguridad | 5 | FE; depende de US-01; BE proporciona el contrato de URLs |
| US-05 | Como equipo, necesitamos verificaciones automatizadas y CI inicial | Formato/verificación Ruff, Bandit, ShellCheck más adelante, configuración de pytest; el flujo de CI ejecuta lint/pruebas contra el servicio PostgreSQL; ningún trabajo tiene éxito con fallos | 5 | BE-B/QA; depende de US-01; se ejecuta durante todos los sprints |
| US-06 | Como operador, necesito datos ficticios de demostración sembrados | `seed_demo` idempotente crea tres áreas y cinco usuarios en todos los roles con contraseñas seguras entregadas por variables de entorno; ninguna contraseña comprometida; fixture de aislamiento admin/estándar; comando probado | 4 | BE-A; depende de US-03; QA valida los fixtures |

**Resultado/demostración del Sprint 1:** inicio/cierre de sesión local como usuarios sembrados, migraciones, base de pruebas, borrador de CI. **Paralelo:** FE construye la estructura contra el esqueleto de URLs; BE-B inicia el diseño del adaptador de almacenamiento S3/validación de carga y el esqueleto del módulo Terraform; QA redacta la matriz de roles y los fixtures.

### Sprint 2 — Flujo principal de archivos y almacenamiento (est. 36 pts)

| ID | Historia de usuario | Criterios de aceptación | Est. | Responsable / dependencia |
|---|---|---|---:|---|
| US-07 | Como usuario autorizado, necesito cargas validadas en el servidor hacia almacenamiento privado | Formulario/servicio de carga; lista permitida PDF/PNG/JPEG; máximo 20 MiB; validación de extensión+MIME+firma mágica; no vacío; nombre de visualización saneado; ID UUID y clave S3 opaca generada por el backend; carga con SSE; propietario/área asignados en el servidor; manejo de fallos sin filtrar bucket/clave; evento de auditoría de carga | 13 | BE-B; depende de US-02/03; plantilla de carga FE en paralelo |
| US-08 | Como usuario, necesito listado, búsqueda por nombre de archivo y paginación autorizados | Filtrado de autorización antes de búsqueda/conteo/paginación; lista con el más reciente primero; búsqueda por nombre sin distinguir mayúsculas y con recorte de espacios; 20 por página; eliminados/fuera de alcance excluidos; solo se muestran las acciones permitidas; actualizaciones parciales compatibles con HTMX | 8 | BE-A/BE-B + FE; depende de US-03/04; núcleo de política de autorización |
| US-09 | Como usuario, necesito descargas autenticadas en flujo continuo | La ruta de descarga reautoriza usuario activo/archivo no eliminado; transmite bytes de S3 en flujo continuo; adjunto + nosniff + no-store; sin URL/clave S3 en la respuesta; 404 genérico para inexistente/eliminado/fuera de alcance; auditoría de éxito/denegado sin contenido/claves | 5 | BE-B; depende de US-07/08 |
| US-10 | Como usuario, necesito eliminación lógica de archivos que tengo permitido eliminar | Modal de confirmación de eliminación; permiso según la matriz de roles; establece deleted_at/deleted_by; los quita de todas las listas; URL antigua directa devuelve 404 genérico; objeto S3 conservado; auditoría de eliminación/denegado | 5 | BE-B + FE; depende de US-08; matriz de roles de US-13 |
| US-11 | Como responsable de seguridad, necesito un único servicio de autorización probado | `AuthorizationService` central para ver/descargar/eliminar/auditar/administrar; recarga usuario/activo/archivo actuales; solo propietario para estándar; gerente de área puede descargar archivos estándar de su área pero eliminar solo los propios; alcance de áreas gestionadas actuales del gerente; admin todo; 404 genérico; intentos denegados auditados para archivos concretos | 13 | BE-A; puede iniciar al final del Sprint 1; bloquea US-08/09/10/12/14; QA escribe pruebas unitarias en paralelo |
| US-13 | Como QA, necesito una matriz de pruebas de rol/alcance aplicable | Las pruebas cubren cada acción por rol, restricción de eliminación de gerente de área, alcance multiárea del gerente, todo del admin, UUID directo/IDOR, usuario deshabilitado e inmediatez de cambios de rol/área, archivos eliminados, intentos denegados en auditoría | 8 | QA + BE-A; depende de US-11/08; se ejecuta en Sprints 2–3 |

**Resultado/demostración del Sprint 2:** carga/listado/descarga/eliminación backend con S3 simulado por moto y roles sembrados; UI mínima de archivos; pruebas de IDOR. **Paralelo:** plantillas/modales de archivos FE; suite de integración QA; BE-B inicia Dockerfile de Compose; BE-A inicia servicios/formularios de administración de usuarios.

### Sprint 3 — Administración e historial de auditoría (est. 36 pts)

| ID | Historia de usuario | Criterios de aceptación | Est. | Responsable / dependencia |
|---|---|---|---:|---|
| US-12 | Como auditor/gerente/administrador, necesito un historial de auditoría inmutable y con alcance | Se registran todos los tipos de acción requeridos (inicio de sesión exitoso/fallido/cierre de sesión, carga/descarga/eliminación, descarga/eliminación denegadas); instantáneas de correo+área del actor e ID/nombre del archivo; IP/ID de solicitud/agente de usuario; sin contraseñas/sesión/contenidos; modelo y disparador PostgreSQL de solo adición; sin UI de edición/eliminación; admin ve todo incluidos eventos del sistema; gerente ve eventos propios + instantáneas de área de actores gestionados; estándar/gerente de área 403; filtro por acción/paginación después de la autorización | 13 | BE-A + FE; depende de US-02/11/08/09; QA prueba inmutabilidad/filtrado/paginación |
| US-14 | Como administrador, necesito gestionar el ciclo de vida de usuarios | Lista/creación/edición de usuarios con paginación; exactamente un rol; validación de rol/área (estándar/gerente de área requieren área principal activa; gerente requiere ≥1 área y sin área principal; admin sin área principal/gestionadas); correo normalizado único; contraseña Argon2id con validadores al crear/cambiar; activación/desactivación; protección de rol/desactivación propia; protección del último administrador activo; efecto inmediato en el objetivo; comprobaciones de áreas frescas contra selecciones obsoletas | 13 | BE-A + FE; depende de US-03/11/02; QA prueba protecciones/validación |
| US-15 | Como administrador, necesito gestionar el ciclo de vida de áreas | Lista/creación/edición de áreas; nombres únicos sin distinguir mayúsculas y con recorte; alternar activo; desactivación bloqueada mientras usuarios estándar activos/gerentes de área tengan allí su área principal; las áreas inactivas no se pueden asignar como nuevas (manejo documentado de asignaciones existentes de gerentes); archivos/auditoría históricos conservados; sin reasignación silenciosa | 8 | BE-A + FE; depende de US-03/11; QA prueba bloqueo y reactivación |
| US-16 | Como cualquier usuario, necesito manejo de errores comprensible y sin fugas | Errores de validación/autenticación amigables; sin trazas de pila/SQL/rutas/claves; 404 genérico para inexistente/eliminado/fuera de alcance; 403/404/500 personalizados; fallo de CSRF manejado; los registros incluyen correlación segura de solicitudes | 5 | BE-B + FE + QA; depende de US-04; puede ejecutarse en paralelo antes |
| US-17 | Como ingeniero de seguridad, necesito protección contra abuso y encabezados | ID de solicitud + registro JSON sin campos sensibles; endpoint de salud verifica DB+S3 y devuelve estado seguro; controles de encabezados de seguridad/CSP/redirección HTTPS; límites de tamaño de carga/proxy; imagen sin root; comportamiento de bloqueo de Axes probado | 8 | BE-B; depende de US-02/07; pruebas negativas QA |

**Resultado/demostración del Sprint 3:** el administrador crea/edita usuarios/áreas con protecciones; filtro/paginación de auditoría del gerente; mutación rechazada en auditoría inmutable; estándar/gerente de área 403. **Paralelo:** BE-B puede iniciar el trabajo de contenedor/Compose mientras BE-A completa administración; FE construye plantillas de administración/auditoría; QA automatiza la matriz de roles y casos límite de administración; Terraform comienza con el andamiaje de módulos de red/almacenamiento.

### Sprint 4 — Plataforma de despliegue y operaciones (est. 36 pts)

| ID | Historia de usuario | Criterios de aceptación | Est. | Responsable / dependencia |
|---|---|---|---:|---|
| US-18 | Como operador, necesito contenedores reproducibles y entorno de ejecución Compose | Imagen Python 3.12.16 slim/multietapa, UID no root 10001, dependencias fijadas, collectstatic en compilación, comando Gunicorn, compatible con healthcheck; red privada Compose `proxy/web/db`, volumen EBS persistente, HTTPS automático de Caddy, límites de tamaño, web de solo lectura/tmpfs; variables de entorno de producción fallan rápido; sin secretos en imagen/Compose/ejemplo de env; validación de configuración aprobada | 13 | BE-B; depende de US-07/17; FE no requerido; puede iniciar en paralelo en el Sprint 2 |
| US-19 | Como operador, necesito infraestructura de AWS como código | Módulos de bucket de estado/tabla de bloqueo de bootstrap de Terraform y entorno de demostración para VPC/subred/SG/EIP/EC2/S3/ECR/IAM/OIDC/SSM/CloudWatch; bucket privado cifrado y versionado con ciclo de vida; roles de mínimo privilegio; sin claves estáticas; proveedor/Terraform fijados; fmt/init/validate limpios; entradas/salidas documentadas; prevent_destroy para datos críticos; estimación de costos | 13 | BE-B/BE-A; depende del contrato de US-18/env; puede iniciar en paralelo en el Sprint 3; infraestructura aplicada y verificada en `us-east-2` |
| US-20 | Como desarrollador, necesito CI/CD que despliegue solo después de las puertas | Flujos de trabajo: lint/análisis de seguridad/auditoría de dependencias/verificación de Django/pytest/compilación/Trivy en PR/main; trabajo de despliegue solo desde main con entorno protegido, OIDC, etiqueta SHA inmutable de ECR, carga de activos de despliegue a S3, comando SSM + sondeo, reintentos de prueba de humo pública; flujo de Terraform format/validate/plan; actionlint limpio; sin secretos en texto plano | 10 | BE-B + QA; depende de US-18/19/05; flujo ejecutado y verificado en GitHub Actions con OIDC/ECR/SSM |
| US-21 | Como operador, necesito despliegue seguro en host, respaldo, restauración y reversión | `deploy.sh` obtiene cuatro secretos SSM sin eco, inicia sesión en ECR, descarga la imagen inmutable, inicia/espera db, ejecuta respaldo previo al despliegue, migra, siembra idempotente, compose up/health; la reversión intercambia la imagen registrada; cron de respaldo con SSE/ciclo de vida S3; restauración solo a base nueva con validación; script de humo verifica HTTPS/encabezados/salud/redirección de autenticación; ShellCheck limpio | 8 | BE-B; depende de US-18; revisión de diseño de humo por QA; despliegue, respaldo y simulacro de restauración verificados en AWS real |

**Resultado/demostración del Sprint 4:** compilación Docker/validación de configuración; validación Terraform; validación estática de flujos CI; scripts pasan ShellCheck/sintaxis; guía de despliegue y script de humo listos. **Paralelo:** pulido final de UI FE; QA escribe la lista posterior al despliegue y prepara fixtures sintéticos PDF/PNG/JPEG; BE-A inicia el manual de arquitectura/técnico; el responsable de entrega solicita credenciales AWS/GitHub/DNS.

### Sprint 5 — Documentación, entrega y aceptación (est. 24 pts + reserva)

| ID | Historia de usuario | Criterios de aceptación | Est. | Responsable / dependencia |
|---|---|---|---:|---|
| US-22 | Como evaluador, necesito documentación completa de arquitectura y operaciones | Manual técnico con diagramas de contexto/contenedor/componentes/despliegue/inicio de sesión/descarga, modelo ER, modelo de permisos, elecciones tecnológicas, resúmenes de ADR, modelo de amenazas, escenarios de evolución, variables de entorno, instalación/despliegue, supuestos de costo; guía de operaciones cubre respaldo/restauración, recuperación de archivos, monitoreo, salud, retención de registros, HSTS, reversión, solución de problemas | 8 | BE-A + BE-B; depende del comportamiento implementado/US-18–21; PDF renderizado en `deliverables/` |
| US-23 | Como usuario/evaluador, necesito documentación de usuario y verificación | Marcadores de URL de configuración local/demostración/pruebas en README; manual de usuario con acceso, cuentas de demostración, instrucciones de carga/listado/descarga/eliminación/auditoría/usuarios/áreas según el rol y capturas de la demostración local; lista de verificación de humo por rol; plan de coordinación (este documento); guía de incorporación; PDFs renderizados en `deliverables/` | 8 | FE (UI/manual de usuario) + QA (lista de humo) + BE-A; depende de US-07–17; capturas/PDF locales generados; actualizar capturas del entorno público después del aprovisionamiento |
| US-24 | Como responsable de entrega, necesito un despliegue verificado y aprobación | Aprovisionar bootstrap/demo con planes revisados; crear DNS + cuatro secretos SSM; configurar entorno/OIDC de GitHub; fusionar a main; el flujo despliega; pasan la prueba de humo automatizada + la lista manual de roles; simulacro de respaldo/restauración registrado; decisión de habilitar HSTS; evidencia/capturas/PDFs adjuntos; el entorno permanece disponible durante la evaluación | 8 | Compartido; depende de todo; despliegue, smoke, HSTS `3600` y simulacro de restauración verificados; pendiente cerrar la lista manual completa de roles y capturas públicas opcionales |

**Resultado del Sprint 5:** documentos Markdown/manuales/listas, capturas de la demostración local y PDFs regenerados; validación completa reejecutada; infraestructura, CI/CD, humo HTTPS público, HSTS `3600` y simulacro de restauración verificados en AWS. Permanece como aceptación opcional cerrar la lista manual completa de roles y actualizar capturas públicas; mantenga una reserva para comentarios de revisión.

## 3. Dependencias, paralelización y riesgos de cronograma

Cadena de dependencias: US-01 → US-02/03 → US-11 (política) → US-07/08/09/10/12/14/15 → aceptación de despliegue US-24. CI US-05 comienza temprano y controla todo. Terraform US-19 y Compose US-18 pueden avanzar en paralelo una vez fijado el contrato de configuración/almacenamiento/secretos. FE puede construir las pantallas de estructura/carga/lista/modal/administración contra URLs acordadas mientras aterrizan los servicios BE; QA puede derivar casos manuales de los requisitos de inmediato y automatizarlos a medida que se estabilicen las URLs/políticas.

Riesgos principales y respuestas:

| Riesgo | Probabilidad/impacto | Mitigación / disparador |
|---|---|---|
| Credenciales AWS, DNS u OIDC de GitHub no disponibles para un nuevo entorno | Media / Alto | Validado para la demo desplegada; para nuevos entornos, iniciar validación al inicio del Sprint 3, asignar responsable/fecha límite y escalar si falta acceso |
| Fallo de certificado DNS/TLS o reemplazo por `sslip.io` | Media / Alto | Preferir dominio real; verificar registro A hacia EIP antes de HSTS; registros de Caddy; alternativa temporal documentada; HSTS permaneció deshabilitado hasta verificar y se habilitó en `3600` en la demo desplegada |
| Defecto de autorización/IDOR encontrado tarde | Media / Crítico | Política central + matriz unitaria/de integración desde el Sprint 2; pruebas negativas/denegación en auditoría; revisión de seguridad controla la fusión; sin aplicación solo en plantillas |
| Fuga de secretos en configuración/registros/Terraform | Baja / Crítico | SSM SecureString + rol de instancia, OIDC, sin claves estáticas; pruebas de redacción de registros; revisión de secretos en la lista de PR y auditoría de despliegue |
| Fallo de host único o fallo de restauración de respaldo | Media / Alto | Respaldos diarios + retención de 30 días; restauración/cambio documentados; simulacro de restauración; alarmas; aceptar la limitación de host único para la demostración y documentar evolución a RDS/HA |
| Expansión del alcance o desajuste frontend/backend | Media / Medio | Criterios de aceptación/contratos de URL fijos; demostraciones de sprint; posponer mejoras no esenciales (SPA, MFA, purga) a escenarios de evolución documentados |
| Falta de acceso a Docker/GitHub/AWS en futuros espacios de trabajo | Media / Medio | El despliegue actual ya fue compilado, desplegado y probado; conservar los PDFs/evidencia y usar un entorno con Docker/GitHub/AWS solo si se requiere actualizar capturas públicas o reejecutar E2E completo |
| Tiempo de revisión/miembro del equipo no disponible | Media / Medio | Revisión cruzada de áreas backend; QA es responsable de la lista reproducible; mantener reserva en el Sprint 5; emparejar en Terraform/CI |

Si una historia crítica se retrasa: congelar alcance, priorizar seguridad/autorización y capacidad de despliegue, reasignar entre la pareja backend, dividir la historia por porción entregable y registrar la decisión en el registro ADR/coordinación. Ante un desacuerdo técnico (por ejemplo, microservicios vs. monolito): escribir opciones/consecuencias en un ADR, acotar en el tiempo un spike, decidir según requisitos/capacidad operativa y documentar disparadores de revisión. En un escenario en vivo donde una historia crítica se retrasa, mostrar el tablero de dependencias/riesgos, recortar historias no críticas restantes, negociar un alcance/fecha reducido y preciso, y proteger la puerta de calidad.

## 4. Guía de contribución

### 4.1 Ramificación y commits

- Desarrollo basado en tronco: `main` protegida y siempre desplegable; ramas de corta duración `feature/<topic>`, `fix/<ticket>`, `docs/<topic>`, `chore/<topic>` (por ejemplo, la actual `feature/foundation-auth-files-audit`). Rebase/fusión de `main` con frecuencia, mantener ramas pequeñas y eliminarlas después de la fusión.
- Convención de commits: imperativa, concisa, alcance opcional: `feat(documents): validate upload signatures`, `fix(accounts): block stale inactive area`, `test(audit): cover managed-area visibility`, `docs(ops): document restore cutover`, `chore(ci): add dependency audit`. No comprometa secretos, `.env` poblado, `terraform.tfvars`, planes, estado ni credenciales generadas.
- Nunca haga force-push a `main` protegida; no haga commits directos a `main` una vez habilitada la protección remota. El repositorio local actual no tenía remoto; cuando un remoto esté autorizado, envíe la rama de característica y abra PR(s) para crear el historial requerido.

### 4.2 Proceso de pull request

1. Abra un PR (se permite borrador) con resumen, historia/problema vinculado, notas de riesgo/seguridad, comandos/resultados de prueba, capturas para UI, notas de migración/reversión si corresponde.
2. CI debe pasar: formato/verificación Ruff, Bandit, pip-audit, ShellCheck, verificación de Django, pytest completo con PostgreSQL, compilación/análisis de imagen, Terraform fmt/validate, actionlint/verificaciones de configuración según corresponda.
3. Al menos un revisor (o una autorrevisión documentada con lista de verificación cuando el equipo sea de una sola persona) revisa el diff para corregir seguridad, pruebas y mantenibilidad antes de fusionar. Use comentarios de revisión para discutir defectos y resolver hilos.
4. Para el ejercicio de revisión de código en vivo, un PR con defectos intencionales debe revisarse constructivamente: identifique problemas de autorización/lógica/seguridad, explique el impacto y el cambio solicitado, verifique correcciones y pruebas, apruebe solo después de las verificaciones/evidencia. No fusione con hallazgos bloqueantes sin resolver.
5. Fusión por squash o merge-commit según decisión del equipo con un mensaje convencional; elimine la rama; asegúrese de que el despliegue de `main` tenga éxito antes de continuar.

### 4.3 Lista de verificación de revisión

- [ ] La autorización pasa por `AuthorizationService`; no hay seguridad solo en vistas/plantillas; el estado actual del usuario/archivo se recarga.
- [ ] La matriz de alcance por rol está probada, incluida la restricción de eliminación del gerente de área, gerentes multiárea, acceso denegado por UUID, desactivación/cambios de rol inmediatos.
- [ ] La validación de entrada es del lado del servidor; se mantienen las restricciones de tamaño/tipo/extensión/MIME/firma de archivos; ningún propietario/área/clave S3 controlado por el cliente.
- [ ] Sin URLs directas/prefirmadas de S3; sin secretos, contraseñas, ID de sesión, cookies, tokens, claves de objeto ni bytes de archivo en registros/auditoría/respuestas.
- [ ] Los eventos de auditoría se agregan con instantáneas duraderas; sin ruta de edición/eliminación; intentos denegados auditados solo para archivos concretos existentes.
- [ ] CSRF en formularios que cambian estado; configuración de HTTPS/cookies/encabezados no debilitada en producción; los valores obligatorios de entorno de producción fallan rápido.
- [ ] Las migraciones son reversibles/seguras o el plan directo está documentado; restricciones/índices/disparadores correctos; las pruebas usan datos ficticios y cubren casos límite.
- [ ] El manejo de errores es genérico y comprensible; sin trazas de pila/rutas internas; se preservan las protecciones de cuenta/área.
- [ ] Documentación/guía/lista de humo actualizadas; impacto de despliegue/reversión considerado; CI/verificaciones en verde; sin archivos no relacionados o generados/secretos en el diff.

### 4.4 Definición de terminado

Una historia está terminada cuando se cumplen los criterios de aceptación; el código y la migración se revisaron/fusionaron a `main`; existen pruebas unitarias/de integración relevantes y pasan localmente y en CI; se cubren casos de seguridad/negativos; se verificó el comportamiento de registros/auditoría; configuración/documentación actualizadas; sin defectos bloqueantes conocidos; aceptación demostrada al QA/product owner; impacto de despliegue y ruta de reversión registrados. Una liberación está terminada solo después de validación similar a producción, prueba de humo automatizada, lista manual de roles y aprobación de operaciones en el entorno objetivo.

## 5. Estrategia de pruebas

| Nivel | Alcance | Responsabilidad | Herramientas/entorno | Criterios de salida |
|---|---|---|---|---|
| Unitario | Reglas de autorización por rol/archivo/alcance de auditoría; ayudantes de validación (saneamiento de nombres, firmas, 20 MiB); protecciones de servicio (último admin, autoedición, desactivación de área, validación usuario/área); protecciones de modelo de auditoría de solo adición; generación de claves de almacenamiento | Responsables backend; QA revisa casos | pytest, base de pruebas Django, moto S3; rápido, sin credenciales externas | Todas las ramas de política/lógica de servicio cubiertas; fallos deterministas |
| Integración | Vistas/formularios/URLs Django con PostgreSQL y S3 simulado: inicio/cierre de sesión/límite de intentos, inmediatez de sesión/usuario deshabilitado, carga/lista/búsqueda/paginación, descarga en flujo de contenido/encabezados/sin URL S3, eliminación lógica, 404 genérico IDOR, matriz de roles, gerente multiárea/alcance de auditoría, protecciones admin, filtro/paginación/inmutabilidad de auditoría, idempotencia de siembra | Responsables backend escriben; QA es responsable de cobertura de aceptación/revisión | pytest-django con servicio PostgreSQL 16 real en CI; moto S3; datos ficticios | Suite completa en verde; matriz de roles y rutas negativas ejercitadas; sin secretos en respuestas/registros/auditoría |
| Estático/configuración | Formato/lint Ruff, Bandit, pip-audit, verificación del sistema Django, ShellCheck/sintaxis bash, actionlint, Terraform fmt/validate, análisis de configuración Compose, validación Caddy | Desarrolladores ejecutan localmente; CI aplica | Herramientas fijadas locales/CI | Cero hallazgos sin resolver; versiones de herramientas reproducibles |
| Extremo a extremo/manual | Inicio de sesión en navegador, navegación, carga/descarga/eliminación/búsqueda/paginación para cada rol, flujos de usuarios/áreas admin, pantalla de auditoría, humo de accesibilidad/responsivo, HTTPS/TLS/encabezados/salud público; script de humo posterior al despliegue | QA lidera con apoyo FE/backend; el operador ejecuta la guía | Entorno desplegado real/HTTPS + navegador, archivos sintéticos PDF/PNG/JPG/renombrados/sobretamaño; `scripts/smoke-test.sh` | [Lista basada en roles](smoke-test-checklist.md) aprobada y registrada; capturas tomadas |
| Seguridad/operaciones | Análisis de contenedor, auditoría de dependencias, revisión de secretos, verificaciones de CloudWatch/registros, simulacro de objeto de respaldo/restauración a base nueva, prueba de imagen de reversión, verificación de alarmas | QA + BE-B + responsable de entrega | CI Trivy; entorno AWS | Sin hallazgo crítico/alto sin resolver; evidencia de respaldo/restauración; alarmas/registros observados; reversión comprendida |

**Puerta de despliegue del entorno de pruebas (todas obligatorias):**

- [x] El commit fusionado tiene CI en verde incluidas pruebas, análisis de lint/seguridad, compilación/análisis de imagen, verificaciones de configuración/Terraform.
- [x] Plan de Terraform revisado; DNS/secretos SSM/entorno de GitHub y OIDC configurados; sin secretos en repositorio/estado/planes.
- [x] Imagen Docker/entorno Compose y procedimiento de respaldo/restauración verificados en el entorno objetivo; simulacro de `restore-db.sh` completado en una base temporal.
- [x] La prueba de humo automatizada pasa por HTTPS válido; HSTS habilitado en `3600` tras verificar; registros/CloudWatch/salud muestran datos esperados.
- [ ] Lista manual de roles aprobada o hallazgos críticos corregidos; datos de prueba ficticios; se espera que el entorno permanezca disponible durante la evaluación. (smoke, autenticación admin/estándar y restauración ya verificados; lista completa pendiente)
- [ ] Ruta de reversión registrada; responsable de despliegue y ventana de monitoreo acordados.

Política de datos de prueba: solo usuarios/áreas/documentos ficticios; sin archivos personales/de empresa reales; use fixtures sintéticos; plan de limpieza/restauración para pruebas destructivas; nunca pruebe contra datos de producción con credenciales reales. CI usa secretos de marcador de posición y endpoints locales/moto.

## 6. Incorporación de desarrolladores (objetivo en menos de 30 minutos)

### 6.1 Requisitos previos

- Git, Python 3.12 (idealmente 3.12.16), PostgreSQL 16 (o Docker para PostgreSQL) y `curl`. Docker es opcional para las pruebas pero necesario para la compilación de contenedor/Compose. No se requiere una cuenta de AWS para las pruebas.
- Solicite acceso al repositorio y lea el [README](../README.md), este plan, el [manual técnico](technical-manual.md) y la [guía de operaciones](operations.md).

### 6.2 Ruta rápida (10–20 minutos)

```bash
# 1. Clonar e ingresar (reemplace la URL por el repositorio real)
git clone <repo-url> admosa && cd admosa
git switch main && git pull

# 2. Entorno virtual y dependencias de desarrollo fijadas
python3.12 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -r application/requirements-dev.txt

# 3. Iniciar PostgreSQL 16 (ejemplo si Docker está disponible)
docker run --name admosa-test-db \
  -e POSTGRES_DB=admosa -e POSTGRES_USER=admosa \
  -e POSTGRES_PASSWORD=test-only-database-password \
  -p 5432:5432 -d postgres:16.4-bookworm

# 4. Configurar el entorno de prueba/desarrollo (nunca comprometa estos valores)
export DJANGO_SETTINGS_MODULE=config.settings.test
export POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432
export POSTGRES_DB=admosa POSTGRES_USER=admosa
export POSTGRES_PASSWORD=test-only-database-password

# 5. Ejecutar pruebas y verificaciones de calidad
cd application
pytest -q
cd ..
ruff format --check application && ruff check application
```

Si ya tiene PostgreSQL, cree una base de datos/usuario y configure esas variables de entorno; no se necesita Docker para pytest. El ejemplo de PostgreSQL de este espacio de trabajo usó el puerto `55432` en `/home/david/.local/pgdata-admosa`, pero cualquier PostgreSQL 16 local sirve.

### 6.3 Ejecutar la aplicación en un navegador con S3 simulado local (opcional, 10 minutos)

Con las mismas variables de entorno de PostgreSQL más credenciales arbitrarias no secretas para moto:

```bash
# Terminal 1: S3 simulado local compatible
moto_server -p 5000

# Terminal 2: crear un bucket local una vez
python -c "import boto3; boto3.client('s3', endpoint_url='http://127.0.0.1:5000', region_name='us-east-2', aws_access_key_id='testing', aws_secret_access_key='testing').create_bucket(Bucket='admosa-local', CreateBucketConfiguration={'LocationConstraint':'us-east-2'})"

# En la terminal de la app (active .venv, configure el entorno de Postgres como arriba)
export DJANGO_SETTINGS_MODULE=config.settings.local
export AWS_REGION=us-east-2 S3_BUCKET_NAME=admosa-local S3_ENDPOINT_URL=http://127.0.0.1:5000
export AWS_ACCESS_KEY_ID=testing AWS_SECRET_ACCESS_KEY=testing
cd application
python manage.py migrate
DEMO_USER_PASSWORD='<fictitious local password>' \
DEMO_ADMIN_PASSWORD='<fictitious local password>' \
python manage.py seed_demo
python manage.py runserver
```

Abra `http://127.0.0.1:8000/accounts/login/` y use `demo.standard@example.test`, etc., con las contraseñas que suministró. La configuración local tiene `DEBUG=True` y valores predeterminados inseguros; nunca la exponga públicamente. Si S3/moto no está ejecutándose, las pantallas de autenticación y administración funcionan pero las cargas/descargas y la verificación de almacenamiento de `/healthz` fallan; inicie moto y cree el bucket.

### 6.4 Dónde mirar y cómo contribuir

1. Lea las historias/criterios de aceptación del sprint actual arriba y revise el tablero/PRs.
2. Elija una historia o error pequeño; cree una rama `feature/<topic>` desde `main` actualizado; ejecute pruebas enfocadas durante el desarrollo y la suite completa/analizadores antes de enviar.
3. Mantenga sincronizados los documentos/guía/lista de humo; nunca comprometa secretos, `.env` generado, estado/planes/tfvars de Terraform.
4. Abra un PR con evidencia; atienda la revisión; fusione solo después de que las verificaciones pasen y se cumpla la Definición de terminado.

Solución rápida de problemas: conexión a la base de pruebas rechazada → confirme que PostgreSQL está ejecutándose y que el host/puerto de entorno coinciden; falta de bucket en `moto` → créelo con el comando anterior; residuos de migraciones/base de pruebas → cree una base de pruebas nueva (las pruebas usan una base de pruebas, nunca apunte `POSTGRES_DB` a producción); problemas de Caddy/Docker → consulte [solución de problemas de operaciones](operations.md#13-troubleshooting). Si está bloqueado por más de 15 minutos, publique el comando, el error y el entorno en el canal del equipo.
