# Manual técnico de ADMOSA

Este manual describe la arquitectura implementada, el modelo de datos, el modelo de autorización, los controles de seguridad, las decisiones, los supuestos operativos y la ruta de evolución de la plataforma ADMOSA de gestión segura de archivos. Refleja el código de este repositorio; no afirma que se hayan aprovisionado recursos de AWS ni un entorno público.

## 1. Alcance, supuestos y documentos fuente

- Sistema: aplicación web de demostración de tenant único para gestión de archivos con alcance por rol y área.
- Tiempo de ejecución: Django 5.2.20 sobre Python 3.12.16, PostgreSQL 16.4, Caddy 2.8.4, imagen de ejecución Docker Compose 2.29.7, Terraform 1.9.8 / proveedor AWS 5.82.2 para `us-east-2`.
- Requisitos fuente: [requisitos](../admosa-project-documents/01-requirements.md), [propuesta de arquitectura](../admosa-project-documents/03-architecture-proposal.md), [registro de ADR](../admosa-project-documents/04-architecture-decision-log.md) y [especificación de la aplicación](../admosa-project-documents/05-application-specification.md).
- Procedimientos operativos: [guía de operaciones](operations.md). Pasos de aceptación basados en roles: [lista de verificación de humo](smoke-test-checklist.md).

Supuestos confirmados en la implementación:

| Tema | Elección implementada |
|---|---|
| Tipos de archivo permitidos | PDF (`application/pdf`), PNG (`image/png`), JPEG (`image/jpeg`), 1 byte–20 MiB |
| Desactivación de área | Bloqueada mientras cualquier usuario activo o gerente de área tenga esa área como principal |
| Visibilidad de auditoría | El administrador ve todos los eventos, incluidos eventos del sistema sin actor; el gerente ve eventos propios más actores cuya instantánea de área del evento está en un área gestionada actualmente; sin acceso a la pantalla para usuarios estándar o gerentes de área |
| Retención de auditoría | Las filas de la aplicación se conservan indefinidamente en la demostración; los registros de CloudWatch se retienen 30 días; los objetos de respaldo expiran después de 30 días |
| Objetos de archivo eliminados | Eliminados lógicamente en PostgreSQL; las versiones de objeto S3 permanecen para la demostración; no se incluye un trabajo de purga |
| Nombre de host | Se prefiere un dominio real; alternativa temporal `sslip.io` documentada en la guía |
| DNS / TLS | El operador crea un registro A hacia la IP elástica; Caddy obtiene certificados de Let's Encrypt |
| Secretos | Cuatro parámetros SSM SecureString obtenidos por el rol de EC2 al momento del despliegue |
| Datos de demostración | Los usuarios y áreas sembrados son ficticios; consulte [README](../README.md#demo-data) |

## 2. Elecciones tecnológicas

| Capa | Implementación | Justificación |
|---|---|---|
| Web/backend | Django 5.2.20, plantillas renderizadas en servidor + HTMX + Bootstrap | Autenticación, sesiones, CSRF, ORM, migraciones y formularios integrados; no se necesita una compilación/ejecución SPA separada para pantallas tipo CRUD |
| Base de datos | Contenedor PostgreSQL 16.4, volumen respaldado por EBS | Restricciones relacionales, transacciones, índices, disparador de auditoría y ruta directa a RDS |
| Almacenamiento de objetos | Bucket S3 privado y versionado, cifrado del lado del servidor | Almacenamiento duradero de bytes independiente del sistema de archivos del contenedor; sin URLs públicas ni prefirmadas |
| Servidor WSGI | Gunicorn 27.0.1, 3 workers, 2 hilos | Modelo de workers acotado detrás de Caddy; contenedor sin root y de solo lectura |
| Archivos estáticos | Almacenamiento estático comprimido de WhiteNoise 6.12.0 | Sirve los activos estáticos recopilados desde la aplicación sin una capa CDN separada |
| Proxy inverso/TLS | Caddy 2.8.4 | HTTPS automático, redirección HTTP→HTTPS, normalización de encabezados y límite de tamaño de solicitud |
| Limitación de inicio de sesión | django-axes 9.1.1 sobre modelo de caché/sesión respaldado por base de datos | Bloqueo por correo normalizado + IP de cliente, 5 fallos / periodo de enfriamiento de 15 minutos, HTTP 429 |
| Cliente AWS | boto3 1.45.8 | Operaciones privadas de S3 con credenciales del rol de instancia |
| Infraestructura | Terraform con `hashicorp/aws` 5.82.2 | VPC, EC2, EIP, S3, ECR, IAM, OIDC, CloudWatch y SSM reproducibles |
| Contenedores | Imagen Docker Python 3.12.16, UID 10001; Compose | Empaquetado reproducible y orquestación en un solo host |
| CI/CD | GitHub Actions, OIDC, ECR, S3, SSM | Sin claves de nube estáticas; despliegue solo desde main después de verificaciones/pruebas/compilación/análisis |

## 3. Diagramas de arquitectura

### 3.1 Contexto del sistema

```mermaid
flowchart LR
    U[Usuarios estándar / gerentes de área]:::person
    M[Gerentes]:::person
    A[Administradores]:::person
    S[Plataforma web ADMOSA<br/>Django + Caddy en EC2]:::system
    LE[Let's Encrypt]:::external
    S3[Amazon S3<br/>archivos privados, respaldos, activos de despliegue]:::external
    CW[Registros, métricas y alarmas de CloudWatch]:::external
    SSM[AWS Systems Manager / SSM Parameter Store]:::external
    GH[GitHub Actions + ECR]:::external

    U -->|HTTPS| S
    M -->|HTTPS| S
    A -->|HTTPS| S
    S -->|desafío ACME| LE
    S -->|API HTTPS privada| S3
    S -->|registros, métricas| CW
    S -->|instancia administrada, obtención de secretos| SSM
    GH -->|imagen inmutable + comando de despliegue| SSM
    GH -->|imagen push / activos de despliegue| S3
    GH -.->|descarga de imagen ECR por rol de instancia| S

    classDef person fill:#e8f1ff,stroke:#3178c6
    classDef system fill:#e7f7ec,stroke:#2f9e44
    classDef external fill:#f5f5f5,stroke:#777
```

### 3.2 Vista de contenedores

```mermaid
flowchart TB
    B[Navegador<br/>cookie de sesión HTTPS + token CSRF]
    subgraph HOST[Un solo host EC2 - Docker Compose]
        P[proxy<br/>Caddy 2.8.4<br/>puertos 80/443]
        W[web<br/>Django + Gunicorn + WhiteNoise<br/>UID 10001, interno:8000]
        D[db<br/>PostgreSQL 16.4<br/>interno:5432]
        V[(Volumen Docker respaldado por EBS<br/>datos de PostgreSQL)]
        CA[CloudWatch Agent<br/>métricas y registros del host]
    end
    S3[(Bucket S3 privado)]
    CW[(CloudWatch)]

    B -->|HTTP/HTTPS| P
    P -->|HTTP + X-Forwarded-*| W
    W -->|SQL| D
    D --- V
    W -->|HTTPS, rol de instancia| S3
    W -->|registros JSON| P
    P -->|registros JSON de acceso/TLS| CW
    W -->|registros JSON vía awslogs| CW
    CA -->|espacio de nombres de métricas ADMOSA/admosa-demo + registros| CW
```

Los contenedores usan una red privada de Compose. Solo `proxy` publica puertos; `web` y `db` no son accesibles desde internet. El sistema de archivos raíz de `web` es de solo lectura con `/tmp` en tmpfs; su healthcheck envía el `Host` de producción configurado y `X-Forwarded-Proto: https` a través de la configuración de Django consciente de Caddy.

### 3.3 Componentes del backend

```mermaid
flowchart LR
    MW[core.middleware<br/>RequestIDMiddleware, ActiveUserMiddleware,<br/>SecurityHeadersMiddleware]
    AUTHN[accounts<br/>vistas de inicio/cierre de sesión, servicio de autenticación,<br/>límite de Axes, modelo User]
    AUTHZ[core.authorization<br/>AuthorizationService<br/>capa central de políticas]
    FILES[documents<br/>vistas, formularios, FileService,<br/>StorageService]
    ORG[organization<br/>Area, ManagerArea,<br/>vistas/formularios/servicios de administración]
    USERS[administración de accounts<br/>UserAdministrationService,<br/>vistas/formularios]
    AUDIT[audit<br/>AuditService + AuditEvent,<br/>vistas de solo lectura]
    DB[(PostgreSQL)]
    ST[(S3)]

    MW --> AUTHN
    MW --> FILES
    MW --> ORG
    MW --> USERS
    MW --> AUDIT
    AUTHN --> AUTHZ
    AUTHN --> AUDIT
    FILES --> AUTHZ
    FILES --> AUDIT
    FILES --> ST
    ORG --> AUTHZ
    USERS --> AUTHZ
    AUDIT --> AUTHZ
    AUTHN --> DB
    FILES --> DB
    ORG --> DB
    USERS --> DB
    AUDIT --> DB
```

Responsabilidades:

- `core`: política de autorización, ID de solicitudes, registro JSON, encabezados de seguridad, endpoint de salud (`/healthz`), aplicación del usuario activo, comando de siembra de demostración.
- `accounts`: modelo de usuario personalizado por correo electrónico, autenticación Argon2id, inicio/cierre de sesión, vistas/servicios de administración de usuarios para administradores.
- `organization`: modelos `Area` y `ManagerArea` más administración de áreas, incluida la protección contra desactivación con asignaciones activas.
- `documents`: metadatos `FileRecord`, validación de carga, adaptador S3, búsqueda/paginación, descarga autenticada en flujo continuo y eliminación lógica.
- `audit`: modelo/servicio `AuditEvent` de solo adición y filtrado/paginación con alcance por rol; las protecciones de modelo más un disparador PostgreSQL impiden actualizaciones/eliminaciones.

### 3.4 Despliegue

```mermaid
flowchart TB
    subgraph AWS[Cuenta de AWS - us-east-2]
        GH[GitHub Actions<br/>rol de despliegue asumido por OIDC]
        ECR[Repositorio ECR<br/>etiquetas SHA inmutables]
        subgraph VPC[VPC + subred pública]
            SG[Security Group<br/>entrada solo 80/443]
            EC2[EC2 Ubuntu 24.04 + EIP<br/>SSM Agent, CloudWatch Agent,<br/>Docker Compose, cron de respaldo diario]
            subgraph COMPOSE[Docker Compose]
                C[Proxy Caddy]
                APP[Web Django]
                PG[(PostgreSQL)]
            end
            EC2 --- COMPOSE
        end
        S3[Bucket S3 privado<br/>objects/, database-backups/, deployment/]
        SSM[SSM Parameter Store<br/>cuatro valores SecureString]
        CW[Grupos de registros + alarmas de CloudWatch]
        IAM[Rol de instancia EC2<br/>S3, SSM, descarga ECR, CloudWatch, respaldo multiparte]
        OIDC[Proveedor OIDC de GitHub]
    end


    GH -->|imagen inmutable push| ECR
    GH -->|cargar activos de despliegue| S3
    GH -->|SendCommand a la instancia| SSM
    GH -->|asumir rol| OIDC
    APP -->|descargar imagen| ECR
    APP -->|leer secretos| SSM
    APP -->|objects/backups/deployment| S3
    APP -->|registros/métricas| CW
    EC2 --- IAM
    SG --- EC2
    GH -->|prueba de humo HTTPS pública| EC2
```

La VPC tiene una subred pública, una puerta de enlace de internet y un endpoint de puerta de enlace de S3. El host EC2 tiene una IP elástica y no tiene puertos de entrada SSH/base de datos/aplicación. GitHub asume un rol de despliegue mediante OIDC y envía `/opt/admosa/deploy/scripts/deploy.sh <sha>` a través de SSM; el despliegue descarga la imagen inmutable, respalda la base de datos, ejecuta migraciones y `seed_demo`, y luego inicia/verifica Compose.

### 3.5 Secuencia de inicio de sesión

```mermaid
sequenceDiagram
    actor Usuario
    participant Proxy as Caddy
    participant View as accounts.login_view
    participant Axes as django-axes
    participant Auth as Servicio de autenticación
    participant DB as PostgreSQL
    participant Audit as AuditService
    participant Session as Sesión de Django

    Usuario->>Proxy: GET /accounts/login/
    Proxy->>View: reenviar solicitud
    View-->>Usuario: formulario de inicio de sesión + cookie CSRF
    Usuario->>Proxy: POST correo/contraseña/CSRF
    Proxy->>View: POST reenviado
    View->>Axes: verificar bloqueo de fallos para correo + IP de cliente
    alt Bloqueado
        Axes-->>View: bloqueo
        View-->>Usuario: HTTP 429 + Retry-After
    else Permitido
        View->>Auth: validar correo/contraseña contra usuario activo
        Auth->>DB: obtener correo normalizado + verificar Argon2id
        alt Credenciales inválidas o usuario inactivo
            Auth-->>View: fallo
            View->>Audit: LOGIN_FAILURE (sin actor si es desconocido, metadatos seguros)
            View-->>Usuario: error genérico de credenciales inválidas
        else Válido
            Auth-->>View: usuario
            View->>Session: rotar clave de sesión, iniciar sesión, establecer sesión de autenticación
            View->>Audit: LOGIN_SUCCESS con instantánea de actor/área
            View-->>Usuario: 302 /files/
        end
    end
```

Las contraseñas, ID de sesión y valores de cookies nunca se registran ni se auditan. Los eventos de auditoría de inicio de sesión fallido omiten la contraseña intentada y no revelan si el correo existe.

### 3.6 Secuencia de descarga de archivos

```mermaid
sequenceDiagram
    actor Usuario
    participant Proxy as Caddy
    participant View as documents.file_download
    participant Authz as AuthorizationService
    participant DB as PostgreSQL
    participant Storage as StorageService (boto3)
    participant S3 as Bucket S3 privado
    participant Audit as AuditService

    Usuario->>Proxy: GET /files/{uuid}/download/
    Proxy->>View: reenviar solicitud con sesión
    View->>Authz: can_download_file(current_user, file_record)
    Authz->>DB: recargar usuario activo + archivo activo no eliminado
    alt No permitido o archivo inexistente/eliminado
        Authz-->>View: False
        View->>Audit: DENIED_FILE_DOWNLOAD cuando existe un archivo concreto
        View-->>Usuario: 404 genérico
    else Permitido
        Authz-->>View: True
        View->>Storage: get_object(s3_object_key) mediante rol de instancia
        Storage->>S3: GetObject (HTTPS privado)
        S3-->>Storage: cuerpo en flujo + metadatos
        Storage-->>View: respuesta en flujo
        View->>Audit: FILE_DOWNLOAD con actor + instantánea del archivo
        View-->>Usuario: adjunto en flujo, nosniff, no-store, sin URL S3
    end
```

## 4. Modelo de datos

```mermaid
erDiagram
    AREA {
        bigint id PK
        varchar name UK
        bool is_active
        datetime created_at
        datetime updated_at
    }
    USER {
        bigint id PK
        varchar email UK
        varchar role
        bigint area_id FK "nullable; requerido para STANDARD_USER/AREA_MANAGER"
        bool is_active
        datetime date_joined
    }
    MANAGER_AREA {
        bigint id PK
        bigint manager_id FK
        bigint area_id FK
        datetime created_at
    }
    FILE_RECORD {
        uuid id PK
        bigint owner_id FK
        bigint area_at_upload_id FK "nullable para cargas de gerente/admin"
        varchar original_filename
        varchar s3_object_key UK
        varchar content_type
        bigint size_bytes
        datetime uploaded_at
        datetime deleted_at "nullable"
        bigint deleted_by_id FK "nullable"
    }
    AUDIT_EVENT {
        bigint id PK
        datetime occurred_at
        varchar action_type
        varchar outcome
        varchar reason_code
        bigint actor_user_id FK "nullable"
        varchar actor_email_snapshot
        bigint actor_area_id_snapshot
        varchar actor_area_name_snapshot
        uuid target_file_id
        varchar file_name_snapshot
        inet source_ip
        uuid request_id
        text user_agent
    }
    DJANGO_SESSION {
        varchar session_key PK
        text session_data
        datetime expire_date
    }

    AREA ||--o{ USER : "área principal"
    AREA ||--o{ MANAGER_AREA : "asignada a"
    USER ||--o{ MANAGER_AREA : "gestiona"
    USER ||--o{ FILE_RECORD : "posee"
    AREA ||--o{ FILE_RECORD : "área al cargar"
    USER ||--o{ AUDIT_EVENT : "actor"
```

Restricciones e invariantes clave:

- El correo electrónico es único sin distinguir mayúsculas y se almacena normalizado (recortado/minúsculas).
- Los usuarios estándar y gerentes de área requieren un área principal activa; los gerentes y administradores no tienen área principal y los gerentes deben tener al menos un área para el uso operativo normal (validado en los servicios de la aplicación).
- Los usuarios activos asignados a un área inactiva se rechazan; las asignaciones de área principal activa impiden la desactivación del área.
- Las filas de archivos se identifican con ID de aplicación UUID aleatorios; el navegador nunca elige la clave S3 (`objects/YYYY/MM/<file_uuid>` generada por el backend).
- `area_at_upload` es inmutable y registra el área del propietario al momento de la carga; un archivo cargado por un administrador o gerente no tiene área. Una carga propia de un gerente sigue siendo visible/eliminable mediante la propiedad aunque no tenga área.
- La coherencia de tamaño/tipo de contenido/eliminación y correo/rol/área son restricciones de verificación de la base de datos; la eliminación establece `deleted_at` y `deleted_by` juntos.
- Los eventos de auditoría son de solo adición en la capa ORM/servicio y están protegidos por un disparador PostgreSQL contra `UPDATE`/`DELETE`. Las instantáneas preservan el correo/área del actor y el ID/nombre del archivo después de cambios posteriores o eliminación lógica. No hay cascadas de clave externa que borren el historial.

## 5. Modelo de autorización y permisos

`core.authorization.AuthorizationService` es la única capa de políticas. Quienes llaman dirigen todas las decisiones de listado/descarga/eliminación/auditoría/administración a través de ella; las plantillas solo ocultan controles no disponibles.

| Acción | Usuario estándar | Gerente de área | Gerente | Administrador |
|---|---|---|---|---|
| Cargar | Su propia área activa | Su propia área activa (incluidos contexto propio y de usuarios estándar) | Cualquier rol activo; su propio archivo no tiene área | Cualquiera; su propio archivo no tiene área |
| Ver/descargar | Archivos propios | Archivos propios + archivos de usuarios estándar en su área al cargar | Archivos propios + archivos cuyo área de carga se gestiona actualmente | Todos los archivos no eliminados |
| Eliminar | Archivos propios | Solo archivos propios (no archivos de usuarios estándar) | Archivos propios + archivos de áreas gestionadas (incluidos archivos de gerentes de área) | Todos los archivos no eliminados |
| Auditoría | Sin acceso (403) | Sin acceso (403) | Eventos propios + eventos cuya instantánea de área del actor está en áreas gestionadas actualmente | Todos los eventos, incluidos eventos del sistema |
| Gestionar usuarios/áreas | No (403) | No (403) | No (403) | Sí |

Definiciones y detalles de aplicación:

- El rol y el alcance se recargan de PostgreSQL en cada solicitud protegida (`_current_user`), incluidos el indicador activo y el área principal actual; los usuarios deshabilitados se rechazan de inmediato incluso con una sesión existente.
- La autorización de archivos recarga la fila del archivo y excluye archivos eliminados lógicamente (`_current_file`); un UUID inexistente, eliminado o fuera de alcance produce el mismo 404 genérico, evitando filtrar la existencia.
- Las consultas de lista/búsqueda/conteo/paginación aplican primero el queryset autorizado, luego búsqueda y paginación.
- La visibilidad del gerente usa las asignaciones actuales de `ManagerArea` y la instantánea inmutable del área al momento de la carga del archivo.
- Los gerentes de área pueden ver/descargar archivos de usuarios estándar de su área principal pero solo pueden eliminar archivos propios.
- El filtrado de auditoría se aplica antes del filtrado por tipo de acción y la paginación.
- Autoprotección del administrador: no puede cambiar su propio rol ni desactivarse; el último administrador activo no puede ser desactivado ni degradado. La lógica de servicio valida esto en una sola transacción.
- La gestión de usuarios valida áreas frescas para usuarios estándar/gerentes de área, rechaza asignaciones obsoletas/inactivas, normaliza campos específicos del rol y aplica los requisitos de correo duplicado y áreas de gerente.
- La desactivación de áreas verifica usuarios estándar activos y gerentes de área asignados al área y actualiza el indicador activo de forma atómica con la validación.

## 6. Validación de carga, almacenamiento y eliminación

Ruta de carga (`documents.FileService` + `StorageService`):

1. Requerir un usuario activo autenticado con permiso de carga.
2. Validar presencia, tamaño no vacío y `<= 20 MiB` antes de aceptar.
3. Sanear el nombre de visualización (eliminar componentes de ruta/caracteres de control) conservando solo metadatos.
4. Aplicar la lista permitida de extensiones (`.pdf`, `.png`, `.jpg`, `.jpeg`) coherente con el tipo MIME declarado y la firma de bytes mágicos del servidor (`%PDF-`, firma PNG, SOI/marcadores JPEG); rechazar desajustes con errores seguros para el usuario.
5. Derivar el propietario y `area_at_upload` en el servidor a partir del usuario actual; los clientes no pueden establecerlos.
6. Generar ID de archivo UUID y clave de objeto S3 opaca; cargar con SSE (`AES256`) al bucket privado; persistir metadatos y auditar `FILE_UPLOAD`.
7. Ante un fallo de almacenamiento después de crear el objeto, el servicio registra un resultado de fallo seguro, evita exponer claves y no autoriza silenciosamente un registro roto (los objetos huérfanos se registran sin detalles sensibles).

La descarga transmite los bytes del objeto S3 a través de Django (`StreamingHttpResponse`) después de la autorización; los encabezados de respuesta impiden el sondeo/caché y usan disposición de adjunto. No se devuelve al navegador ningún endpoint S3, nombre de bucket, clave de objeto ni URL prefirmada.

La eliminación es solo lógica: establece `deleted_at`/`deleted_by`, registra `FILE_DELETE` y deja el objeto S3 y sus versiones en su lugar. Los archivos eliminados desaparecen de todos los listados y devuelven un 404 genérico en el acceso directo. Las reglas de ciclo de vida de S3 cubren los respaldos de base de datos y las versiones no actuales; los objetos de archivo intencionalmente no tienen ciclo de vida de eliminación en la demostración.

## 7. Controles de seguridad y modelo de amenazas

| Amenaza | Impacto | Prevención / mitigación | Riesgo residual y operaciones |
|---|---|---|---|
| Acceso no autorizado a archivos de otro usuario o IDOR por manipulación de UUID | Violación de confidencialidad | `AuthorizationService` del lado del servidor en cada solicitud; recargar usuario/archivo activo; 404 genérico para inexistente/eliminado/fuera de alcance; ID UUID4; sin URLs directas de S3; auditar intentos denegados | Un operador privilegiado de DB/EC2 puede eludir la aplicación; restrinja el acceso a SSM/IAM/base de datos y rote credenciales |
| Robo o uso indebido de sesión | Toma de cuenta | Solo HTTPS, cookies Secure/HttpOnly/SameSite=Lax, rotación de sesión al iniciar sesión, expiración de 8 horas, CSRF en cambios de estado, verificación inmediata de desactivación, cierre de sesión limpia la sesión | Malware/navegador comprometido; sin MFA en la demostración; use acceso de corta duración y una estación de trabajo segura para operadores |
| Fuerza bruta de inicio de sesión | Compromiso de credenciales / denegación de servicio | Hash Argon2id, errores genéricos, bloqueo de django-axes de 5 fallos/15 min por correo+IP con Retry-After, auditoría de inicio de sesión fallido | Botnets distribuidas/rotación de IP pueden eludir el límite por IP; agregue MFA/WAF/limitación central de tasa para producción |
| Carga maliciosa de archivos / polyglot | Malware almacenado, sondeo de contenido, agotamiento de recursos | Lista permitida reducida PDF/PNG/JPEG, verificaciones de extensión+MIME declarado+bytes mágicos, límites de 20 MiB y tamaño de proxy, claves de almacenamiento generadas, descarga como adjunto + nosniff, sin renderizado en línea | Los archivos aún pueden contener exploits para lectores PDF/imagen del cliente; escanee con AV/CDR antes de abrir o agregue una canalización de cuarentena |
| Acceso público o no intencional a S3 | Divulgación/eliminación de datos | Bloqueo de acceso público, ACL exigidas por propietario, política de bucket solo TLS, acciones IAM explícitas para el rol de instancia y rol de respaldo, activos de despliegue privados, sin URLs públicas/prefirmadas; la política del bucket niega a roles noapp `objects/*` | Política IAM futura mal configurada o credenciales de operador; revise cambios de Terraform/IAM y use monitoreo de CloudTrail |
| Fuga de credenciales/secretos | Compromiso total de app/DB/AWS | Sin secretos en Git/Terraform/user data/config.env/Compose; SSM SecureString obtenido al desplegar mediante rol de instancia; OIDC de GitHub en lugar de claves estáticas; `# nosec` solo para el valor predeterminado DEBUG no de despliegue; redacción de registros evita cookies/contraseñas/claves | Acceso de operador a SSM/sesión y memoria de procesos del entorno; use mínimo privilegio, aprobaciones, rotación de secretos y evite volcar el entorno |
| Manipulación o pérdida del historial de auditoría | Pérdida de rendición de cuentas | Protecciones de servicio/ORM de solo adición, disparador PostgreSQL que bloquea UPDATE/DELETE, campos de instantánea, pantalla de auditoría restringida, respaldos administrados de DB | El propietario de DB puede desactivar el disparador; el compromiso de DB/EC2 tiene alto impacto; restrinja cuentas privilegiadas y monitoree cambios de esquema/disparadores |
| Puertos de base de datos/administración expuestos | Compromiso directo de DB / pivote | Grupo de seguridad con entrada solo 80/443; DB y web solo internos; sin entrada SSH; administración vía SSM; volumen EBS no público | Cambio mal configurado de SG; aplique revisión de Terraform y no edite manualmente los SG |
| Agotamiento de recursos / DoS | Interrupción / pico de costos | Límites de tamaño de solicitud de Caddy, límite de carga de 20 MiB, workers/tiempos de espera acotados de Gunicorn, contenedor web de solo lectura, límites de memoria, alarmas de CloudWatch, tmpfs de 256 MiB | Un solo host es un punto único de fallo; un DDoS volumétrico requiere CloudFront/WAF/ALB a escala de producción |
| Pérdida de respaldo o fallo de restauración | Pérdida de datos / interrupción extendida | `pg_dump` diario a S3 `database-backups/`, ciclo de vida de 30 días, versionado, SSE, política restringida de bucket, restauración documentada a base nueva y cambio de tráfico | RPO de hasta 24 horas; EBS no es un respaldo; practique simulacros de restauración y monitoree registros/cron de respaldo |
| Compromiso de cadena de suministro o dependencias | Ejecución de código o robo de datos | Requisitos fijados, fijación tipo digest para la imagen de Python, pip-audit, Bandit, Trivy en CI, etiquetas SHA inmutables de ECR, actualizaciones de dependencias revisadas | Zero-days de imagen base/dependencias entre análisis; use Dependabot y una cadencia de recompilación |

El endpoint de salud `/healthz` no requiere autenticación, devuelve solo `{"status": "ok|error", "checks": {"database": "ok|error", "storage": "ok|error"}}` con HTTP 200/503 y realiza `SELECT 1` más S3 HeadBucket. No expone versiones, rutas ni credenciales.

Encabezados de seguridad: Caddy/Django establecen CSP, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`, política de apertura entre orígenes y (cuando se habilita después de verificar) HSTS. La redirección HTTPS se aplica en producción; Caddy sobrescribe los encabezados reenviados host/proto/for para que los clientes no puedan falsificar las entradas confiables del proxy.

## 8. Resúmenes de registros de decisiones de arquitectura (ADR)

El contexto, las opciones y las consecuencias completos están en el [registro de ADR](../admosa-project-documents/04-architecture-decision-log.md). Decisiones clave:

| ADR | Decisión | Principales alternativas | Consecuencias |
|---|---|---|---|
| Monolito modular + Django | Un proyecto Django dividido en `accounts`, `organization`, `documents`, `audit`, `core`; plantillas renderizadas en servidor + HTMX + Bootstrap | Microservicios, serverless, SPA/React/FastAPI | Despliegue/pruebas más simples; dominio de escalado/fallo compartido; la frontera puede dividirse después si surge propiedad/escalado independiente |
| Base de datos | Contenedor PostgreSQL como registro del sistema; migraciones en Git; ruta de evolución a RDS | MySQL, SQLite, base de documentos | Restricciones/transacciones sólidas para RBAC, archivos, auditoría; el operador debe respaldar y mantener el contenedor en la demostración |
| Almacenamiento de archivos | S3 privado, versionado y cifrado; claves opacas generadas por backend; metadatos en PostgreSQL; flujo a través de Django; eliminación lógica | Disco local/EBS para archivos, URLs directas/prefirmadas de S3, blobs en base de datos | Bytes duraderos y sin fuga de URL pública; salto de red y ancho de banda de aplicación adicionales; costos/operaciones de S3; se necesita política de retención de objetos |
| Sesión y autenticación | Sesiones de Django respaldadas por DB, Argon2id, cookies seguras, CSRF, limitación de django-axes | JWT/sin estado, sesiones en caché Redis del lado del servidor, autenticación personalizada | Revocación/desactivación inmediata y autenticación simple en navegador; búsqueda de sesión en DB por solicitud; limitación distribuida no explícita más allá de DB/caché compartida en el futuro de producción |
| Autorización | `AuthorizationService` central, recarga del estado actual en cada solicitud, instantáneas inmutables del área al cargar, 404 genérico | Verificaciones de rol en vistas/plantillas, caché de permisos en sesión, grupos/permisos de Django solamente | Política consistente y auditable y cambios inmediatos de rol/área; el servicio central se vuelve una ruta caliente y necesita pruebas sólidas; la caché podría agregarse con cuidado con invalidación |
| Despliegue | Un solo EC2 + Docker Compose + EIP, Terraform, SSM, OIDC de GitHub, etiquetas SHA inmutables de ECR, respaldo previo al despliegue | ECS/Fargate, Kubernetes, ASG/RDS multi-AZ, claves estáticas/despliegue SSH | Bajo costo y operaciones simples para la demostración; punto único de fallo y RPO de 24 h; escala moviendo RDS/ALB/ECS y promoción de imágenes en CI |
| Inmutabilidad de auditoría | Protecciones de modelo de solo adición + disparador PostgreSQL + instantáneas; pantalla restringida | Registro solo en aplicación, tabla mutable, almacenamiento WORM externo | Protección sólida en la aplicación y legibilidad después de cambios; el propietario privilegiado de DB conserva riesgo de omisión; archivo a largo plazo/WORM es evolución |

## 9. Resumen de operaciones

La guía completa está en [docs/operations.md](operations.md). Datos clave:

- **Respaldo:** el cron de EC2 ejecuta `backup-db.sh` diariamente; el `pg_dump` en formato personalizado se carga en `database-backups/`; ciclo de vida de 30 días; ejecución manual disponible. RPO ≤ 24 horas; el volumen EBS no es un respaldo.
- **Restauración/cambio de tráfico:** `restore-db.sh` requiere una clave de respaldo y una base de datos de destino nueva en minúsculas, verifica el archivo y no elimina/sobrescribe la base activa. El operador verifica, opcionalmente actualiza `POSTGRES_DB` en el `config.env` no secreto y vuelve a desplegar; la reversión se basa en la imagen, no en revertir migraciones.
- **Monitoreo:** grupos de registros de CloudWatch `/admosa/demo/web`, `/admosa/demo/proxy`, `/admosa/demo/host`, retención de 30 días; alarmas para estado de instancia, CPU >80%, disco >85%, memoria >85%; acciones SNS opcionales; espacio de nombres de métricas `ADMOSA/admosa-demo`.
- **Salud:** `/healthz` verifica PostgreSQL + S3; el healthcheck de Docker web usa el Host/encabezados HTTPS de producción según la ruta habitual; Caddy y los registros cubren TLS/proxy.
- **HSTS:** permanece deshabilitado de forma predeterminada (`DJANGO_SECURE_HSTS_SECONDS=0`) hasta verificar DNS, certificado, HTTPS y pruebas de humo; el entorno de demostración verificado lo habilitó en `3600`, y puede aumentarse con un max-age conservador seguido de redepliegue/verificación.
- **Secretos:** cuatro valores SSM SecureString; el `config.env` del host no es secreto y tiene modo 0644; ningún secreto en el estado de Terraform/user data/Git/Compose. Se deben restringir el acceso a SSM y los permisos IAM.
- **Reversión:** `rollback.sh` intercambia las etiquetas de imagen inmutables actual/anterior registradas y ejecuta Compose; las migraciones son solo hacia adelante, así que se usa restauración/cambio de tráfico cuando hay duda de compatibilidad de esquema.
- **Supuestos de costo:** un `t3.small` bajo demanda, 30 GB gp3, IPv4 pública, uso moderado de S3/CloudWatch/ECR/DynamoDB: aproximadamente **$27–40/mes** sin contar dominio, impuestos, soporte y gran transferencia de datos; consulte el desglose en la guía.

## 10. Variables de entorno

El Compose de producción requiere estas (los secretos solo provienen de SSM al desplegar; los valores de configuración del host están en el `/opt/admosa/config.env` no secreto):

| Variable | Requerida | Propósito / ejemplo |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | Sí | `config.settings.production` |
| `DJANGO_SECRET_KEY` | Sí | Secreto de Django desde SSM `django_secret_key`; nunca se compromete |
| `DJANGO_ALLOWED_HOSTS` | Sí | Host(s) público(s) separados por comas, ej. `files.example.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Sí | Orígenes HTTPS separados por comas, ej. `https://files.example.com` |
| `POSTGRES_DB` | Sí | Nombre de la base de datos, ej. `admosa` |
| `POSTGRES_USER` | Sí | Usuario de la base de datos, ej. `admosa` |
| `POSTGRES_PASSWORD` | Sí | SSM `postgres_password` |
| `POSTGRES_HOST` | Sí | `db` en Compose |
| `POSTGRES_PORT` | Sí | `5432` en Compose |
| `AWS_REGION` | Sí | `us-east-2` |
| `S3_BUCKET_NAME` | Sí | Nombre del bucket privado de salida de Terraform |
| `S3_ENDPOINT_URL` | No | Vacío en AWS; endpoint opcional compatible con S3 para uso local |
| `DEMO_USER_PASSWORD` | Sí (siembra) | SSM `demo_user_password`; solo siembra, sin valor predeterminado comprometido |
| `DEMO_ADMIN_PASSWORD` | Sí (siembra) | SSM `demo_admin_password` |
| `DJANGO_SECURE_HSTS_SECONDS` | No (predeterminado 0) | Habilitar solo después de verificar HTTPS; demo verificada en `3600` |
| `APP_IMAGE` | Sí (Compose) | URI/etiqueta de imagen inmutable de ECR; ejemplo de desarrollo local `admosa-web:local` |
| `DOMAIN` | Sí (proxy) | Nombre de host público usado por Caddy para TLS/redirección HTTP |
| `DJANGO_DEBUG` | No | Debe ser false/no definido en producción |
| `DJANGO_LOG_LEVEL` | No | Predeterminado `INFO`; JSON estructurado a stdout |
| `POSTGRES_CONN_MAX_AGE` | No | Predeterminado `60` segundos |

Compose local usa [deploy/.env.example](../deploy/.env.example) con secretos de marcador de posición y no es para despliegue público. Las variables de Terraform (`domain`, `bucket_name`, `github_repository`, `ssm_parameter_prefix`, SNS opcional, etc.) están documentadas en [infrastructure/environments/demo/terraform.tfvars.example](../infrastructure/environments/demo/terraform.tfvars.example) y en la guía de operaciones.

## 11. Instalación y despliegue

Las instrucciones de configuración de pruebas local y servidor de desarrollo están en [README](../README.md#local-setup). Resumen:

1. Instale un entorno compatible con Python 3.12.16 y PostgreSQL 16; `pip install -r application/requirements-dev.txt`; configure variables de entorno de PostgreSQL y `DJANGO_SETTINGS_MODULE=config.settings.test`; desde `application/`, ejecute `pytest -q`.
2. Compile la imagen con `docker build -f application/Dockerfile -t admosa-web:local .`; plantillas Compose en `deploy/`; entorno local mediante `deploy/.env` (nunca se compromete).
3. AWS: inicialice el estado remoto (Terraform 1.9.8), configure el registro A de DNS, aplique `infrastructure/environments/demo`, cree los cuatro valores SSM SecureString, configure OIDC/variables de entorno de GitHub, fusione a `main`; la canalización compila/analiza/envía la imagen inmutable, despliega vía SSM con respaldo previo y migraciones/siembra, y ejecuta la prueba de humo.
4. Mantenga disponible el entorno público de prueba durante la evaluación; no ejecute `terraform destroy` hasta que se autorice explícitamente. El entorno de demostración fue desplegado y verificado en AWS (`us-east-2`) con HTTPS, prueba de humo, HSTS, respaldo y simulacro de restauración.

## 12. Escenarios de evolución

1. **10× usuarios y 1 TB de archivos almacenados:** mueva PostgreSQL a Amazon RDS (Multi-AZ, respaldos automáticos/PITR) y ejecute múltiples instancias de aplicación detrás de un ALB o servicio ECS; almacene sesiones en un backend compartido (Redis/ElastiCache); mueva activos estáticos a CloudFront/S3; agregue procesamiento asíncrono (SQS/Celery) para análisis AV, extracción de metadatos, purga y exportación de auditoría; use ciclo de vida/Intelligent-Tiering de S3 y cargas multiparte; particione/indexe tablas de auditoría calientes manteniendo semántica de solo adición y archivo a S3 Object Lock; agregue métricas/trazas centralizadas (CloudWatch/OpenTelemetry) y WAF/limitación de tasa. El servicio de autorización y la instantánea del área al cargar siguen siendo el modelo de dominio invariante; las fronteras de módulos permiten escalar por separado listados de mucha lectura o reportes de auditoría.
2. **Inicio de sesión corporativo con Microsoft Entra ID:** reemplace el inicio de sesión con contraseña por OAuth 2.0/OIDC de código de autorización + PKCE (por ejemplo, `mozilla-django-oidc` o equivalente mantenido), asigne grupos/declaraciones de Entra a `Role` y áreas mediante un proceso explícito de aprovisionamiento/sincronización o mapeo aprobado por el administrador, conserve usuarios locales de Django solo para cuentas de demostración de servicio si es necesario, aplique MFA/acceso condicional en el IdP y elimine el almacenamiento local de contraseñas para usuarios federados. Mantenga `AuthorizationService` como capa de política de la aplicación; las sesiones siguen del lado del servidor y la desactivación inmediata proviene del IdP más las verificaciones de usuario activo locales. Audite tanto eventos de autenticación del IdP como eventos de la aplicación, conservando instantáneas y evitando almacenar tokens en registros.
3. **Retención y purga automática de archivos eliminados lógicamente:** defina una política de retención global/por área, inicio de retención en `deleted_at`, flujo de trabajo de retención legal/excepciones y rastro aprobado de actor/auditoría. Agregue un trabajo programado/Step Functions/Lambda que consulte registros eliminados lógicamente vencidos, elimine/versione objetos S3 de forma idempotente con IAM de mínimo privilegio, marque el estado purgado o elimine metadatos bajo un registro de retención aprobado y escriba eventos de auditoría de purga. Preserve el historial de auditoría y las instantáneas de archivos; coordine la retención de respaldos para que los respaldos antiguos no superen inesperadamente la política; agregue reportes/dry-run, métricas/alarmas y pruebas de fallos parciales. La demostración actual conserva objetos S3 y no tiene flujo de purga.

## 13. Estado de verificación y limitaciones

- Verificaciones automatizadas verificadas localmente (consulte el README para los recuentos actualizados): pruebas de integración con PostgreSQL y S3 simulado (`moto`), matriz de autorización/roles, validación de carga/límite de 20 MiB, descargas en flujo sin URLs de S3, eliminación lógica, comportamiento de usuario deshabilitado/sesión, inmutabilidad/filtro/paginación de auditoría, reglas de administrador/área, idempotencia de siembra; Ruff, Bandit, pip-audit local, ShellCheck, actionlint, validación de configuración de Caddy, análisis de configuración de Compose y Terraform `init -backend=false`/`validate` para bootstrap y demostración.
- Las capturas en `docs/screenshots/` y los tres PDFs en `deliverables/` se generaron a partir de la aplicación local con datos sintéticos de demostración usando una canalización temporal de Chromium; esas herramientas no son una dependencia del proyecto. Los PDFs se regeneraron tras actualizar el estado de despliegue; las capturas públicas siguen siendo opcionales.
- Verificación del entorno desplegado (`us-east-2`): CI/CD en GitHub Actions y OIDC, imagen inmutable en ECR, despliegue por SSM, plan/apply de Terraform, emisión ACME con certificado válido, prueba de humo HTTPS pública, encabezados/HSTS `max-age=3600`, inicio de sesión autenticado admin/estándar, CloudWatch Agent/registros/alarmas y simulacro real de `restore-db.sh` a una base temporal (5 usuarios, 3 áreas) sin afectar la base activa.
- El repositorio no contiene secretos ni datos reales de evaluación; las credenciales de demostración residen en SSM y el archivo local de credenciales está fuera del repositorio. La [lista de verificación de humo](smoke-test-checklist.md) manual completa y las capturas del entorno público quedan como verificación de aceptación opcional.
