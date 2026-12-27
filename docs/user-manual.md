# Manual de usuario de ADMOSA

Este manual explica cómo iniciar sesión y usar la aplicación de gestión segura de archivos ADMOSA según su rol. Utilice únicamente documentos y cuentas ficticios en el entorno de evaluación. Nunca cargue documentos personales, confidenciales ni reales de la empresa.

Las capturas de pantalla de este manual se tomaron de la aplicación implementada ejecutándose localmente con datos sintéticos de demostración bajo `config.settings.local` (HTTP localhost). Un despliegue público utiliza `config.settings.production` sobre HTTPS y Caddy; si lo desea, actualice las capturas desde la URL pública después del aprovisionamiento. No se muestran contraseñas ni datos reales.

## 1. Acceso a la aplicación

1. Abra la URL HTTPS pública proporcionada por el coordinador de la evaluación, por ejemplo `https://<domain>/`.
2. La página de inicio de sesión aparece en `/accounts/login/`. Si visita una página protegida sin iniciar sesión, la aplicación lo redirige al inicio de sesión.
3. Ingrese su dirección de correo electrónico y contraseña y seleccione **Iniciar sesión**.
4. Si el inicio de sesión es correcto, llegará a **Archivos** (`/files/`). Use la barra de navegación para acceder a las pantallas disponibles según su rol.
5. Seleccione **Cerrar sesión** en la barra de navegación cuando termine. Cerrar la pestaña del navegador no sustituye el cierre de sesión en una computadora compartida.

El sitio de producción utiliza HTTPS, una sesión de 8 horas, una cookie de sesión `Secure`/`HttpOnly` y protección CSRF en los formularios. Si ve una advertencia de certificado, deténgase e infórmela en lugar de omitir la advertencia.

![Página de inicio de sesión](screenshots/01-login.png)

*Página de inicio de sesión (demostración local).*

### Cuentas de demostración

Las contraseñas se entregan por separado a través del canal seguro del coordinador de la evaluación. No se imprimen aquí ni se reutilizan valores predeterminados del repositorio.

| Cuenta | Rol | Área / áreas gestionadas |
|---|---|---|
| `demo.standard@example.test` | Usuario estándar | Operations |
| `demo.areamanager@example.test` | Gerente de área | Operations |
| `demo.finance@example.test` | Usuario estándar | Finance (ejemplo de aislamiento) |
| `demo.manager@example.test` | Gerente | Operations y Finance |
| `demo.admin@example.test` | Administrador | Sin área principal; gestiona todos los usuarios y áreas |

Si una cuenta se bloquea después de cinco intentos de inicio de sesión fallidos desde el mismo navegador/IP, espere aproximadamente 15 minutos antes de intentarlo de nuevo. Los intentos fallidos se registran en el historial de auditoría.

### Navegación por rol

| Rol | Archivos / Cargar | Auditoría (etiqueta de navegación **Auditoría**) | Usuarios (etiqueta de navegación **Usuarios**) | Áreas (etiqueta de navegación **Áreas**) |
|---|---|---|---|---|
| Usuario estándar | Sí | No (403) | No (403) | No (403) |
| Gerente de área | Sí (propios + usuarios estándar del área principal) | No (403) | No (403) | No (403) |
| Gerente | Sí (propios + áreas gestionadas) | Sí (con alcance) | No (403) | No (403) |
| Administrador | Sí (todos) | Sí (todos) | Sí | Sí |

Los enlaces de navegación no disponibles se ocultan por usabilidad, pero escribir directamente una URL restringida también devuelve HTTP 403 o un 404 genérico para archivos.

## 2. Archivos — todos los roles

Los cuatro roles pueden cargar (cuando están activos y asignados según corresponda), listar, buscar, descargar archivos permitidos y eliminar lógicamente los archivos que tienen permitido eliminar.

![Página de Archivos del gerente con archivos de áreas gestionadas, búsqueda, control de carga y acciones según el rol](screenshots/07-manager-files.png)

*Página de Archivos (vista del gerente en la demostración local).*

### 2.1 Cargar un archivo

1. En la barra de navegación elija **Cargar** (o el botón **Cargar archivo** en `/files/`).
2. Seleccione un archivo y envíe el formulario.
3. Archivos permitidos:
   - PDF — `.pdf`, `application/pdf`;
   - PNG — `.png`, `image/png`;
   - JPEG — `.jpg` o `.jpeg`, `image/jpeg`.
4. El tamaño máximo es **20 MB por archivo**. Los archivos vacíos se rechazan.
5. La extensión del navegador, el tipo de contenido declarado y la firma real del archivo deben coincidir. Renombrar un archivo de texto o HTML a `.pdf` se rechaza. Las indicaciones del cliente son complementarias; el servidor realiza la validación autoritativa.
6. Si la carga es correcta, el nuevo archivo aparece al principio de su lista visible (el más reciente primero). Si la validación falla, lea el mensaje del formulario y corrija el archivo. Nunca se muestran rutas internas, nombres de buckets ni claves de almacenamiento.

Su carga le pertenece a usted; la aplicación establece el propietario y el área al momento de la carga. No puede elegir otro usuario ni otra área.

![Formulario de carga](screenshots/03-upload-form.png)

*Formulario de carga (usuario estándar en la demostración local).*

![Error de validación de carga para un archivo de texto renombrado con extensión .pdf](screenshots/02-upload-validation.png)

*Validación de contenido del lado del servidor que rechaza un archivo de texto renombrado (demostración local).*

### 2.2 Listar, buscar y paginar

- La lista **Archivos** muestra solo los archivos activos (no eliminados) que está autorizado a ver.
- Busque por una parte del nombre original del archivo. La búsqueda no distingue mayúsculas de minúsculas y elimina espacios al inicio y al final.
- Use los controles de paginación para desplazarse entre páginas; se muestran 20 archivos por página (o el tamaño de página configurado en esa vista).
- La autorización se aplica en el servidor antes de la búsqueda, los recuentos y la paginación. Buscar un nombre de archivo que no tiene permitido ver no devuelve filas protegidas.
- Los archivos eliminados ya no aparecen.

### 2.3 Descargar un archivo

1. Localice el archivo y elija **Descargar** (o siga `/files/<file-uuid>/download/` desde la lista).
2. La aplicación recarga sus permisos activos y verifica el archivo, y luego transmite en flujo continuo los bytes almacenados a través del servidor. Un PDF o una imagen puede abrirse o guardarse según su navegador; la respuesta usa disposición de adjunto y `nosniff`.
3. Su navegador no muestra ni utiliza ninguna URL de Amazon S3, nombre de bucket, clave de objeto ni URL prefirmada.
4. Si el archivo fue eliminado, no existe o está fuera de su alcance, la respuesta es una página genérica **404 Not Found**. Esta política evita confirmar si existen archivos protegidos.

![Lista de archivos con controles Descargar y Eliminar según el rol](screenshots/06-area-manager-files.png)

*Controles de descarga, y Eliminar solo para el archivo propio del gerente de área (demostración local).*

### 2.4 Eliminar un archivo (eliminación lógica)

1. Elija **Eliminar** en un archivo que tenga permitido eliminar. Un modal de confirmación muestra el nombre del archivo.
2. Confirme la eliminación en el modal. El archivo deja de estar disponible inmediatamente a través de la aplicación para todos los roles, incluidos su propietario y los administradores.
3. La eliminación es **lógica**, no física: los metadatos registran quién lo eliminó y cuándo, y el objeto almacenado permanece en S3 para la demostración. Un administrador puede necesitar un proceso de recuperación aprobado para casos especiales; no existe una función de recuperación automática.
4. Después de la eliminación, el acceso directo al UUID anterior devuelve el 404 genérico. La eliminación y los intentos denegados se registran en el historial de auditoría.
5. Los archivos que puede eliminar dependen de su rol (consulte las secciones de roles más adelante). Si falta el control Eliminar, un intento directo de POST igualmente se rechaza en el servidor.

![Modal de confirmación de eliminación](screenshots/05-delete-confirmation.png)

*Modal de confirmación de eliminación (demostración local).*

### 2.5 Notas sobre errores y accesibilidad

- Los errores de validación aparecen cerca del campo del formulario o como un aviso; los errores de autenticación son deliberadamente genéricos.
- Los formularios tienen entradas etiquetadas y botones que se pueden enviar con el teclado; las tablas tienen encabezados de columna legibles.
- Si el servicio no está disponible, los operadores pueden usar `/healthz` para verificar el estado de la base de datos y el almacenamiento; los usuarios finales deben informar la interrupción.
- No pegue contraseñas, cookies de sesión ni contenido de documentos en los informes de errores. Comparta la hora aproximada y cualquier ID de solicitud en pantalla si soporte se lo solicita.

## 3. Usuario estándar

Su vista de archivos y sus acciones abarcan **solo los archivos que usted cargó**.

1. **Cargar** — elija `/files/upload/` y agregue un PDF/PNG/JPEG de hasta 20 MB.
2. **Listar/buscar** — solo ve sus propios archivos activos; la búsqueda y la paginación se aplican dentro de ellos.
3. **Descargar** — descargue cualquiera de sus archivos activos. Intentar acceder al UUID de otro usuario (incluido el archivo de un colega de Finance u Operations) produce un 404 genérico.
4. **Eliminar** — puede eliminar solo sus propios archivos.

No tiene acceso a **Auditoría**, **Usuarios** ni **Áreas** (403). Si un administrador cambia su rol, área, estado activo o áreas gestionadas, el cambio surte efecto en su siguiente solicitud protegida sin necesidad de iniciar sesión nuevamente. Una cuenta deshabilitada se rechaza de inmediato incluso en una sesión de navegador abierta.

![Vista de archivos del usuario estándar mostrando solo archivos propios](screenshots/04-standard-files.png)

*Vista del usuario estándar mostrando solo archivos propios (demostración local).*

## 4. Gerente de área

Un gerente de área pertenece a un área principal (por ejemplo, Operations) y tiene visibilidad de archivos para los usuarios estándar de esa área.

1. **Cargar/listar/buscar** — ve sus propios archivos más los archivos cargados por usuarios estándar cuyo área al momento de la carga es su área principal.
2. **Descargar** — puede descargar sus propios archivos y los archivos de usuarios estándar de su área principal. No puede descargar archivos de otra área ni archivos globales de gerentes/administradores; estos devuelven un 404 genérico.
3. **Eliminar** — puede eliminar **solo los archivos que le pertenecen**. Los archivos de usuarios estándar de su área son visibles y descargables pero no muestran el control Eliminar; un POST directo de eliminación devuelve 404 y no elimina el archivo. Esta es una separación deliberada respecto de gerentes y administradores.
4. **Auditoría** — no disponible (403).
5. **Administración** — no disponible (403).

Si su área principal o su rol cambian, su siguiente solicitud usa la nueva asignación. Los archivos conservan su área original del momento de la carga.

![Vista de archivos del gerente de área](screenshots/06-area-manager-files.png)

*Vista del gerente de área: los archivos de Operations de usuarios estándar solo tienen Descargar; el archivo propio del gerente tiene Eliminar (demostración local).*

## 5. Gerente

Un gerente no tiene área principal y está asignado a una o más áreas (por ejemplo, Operations y Finance).

1. **Cargar** — cargue PDF/PNG/JPEG de hasta 20 MB. Su archivo cargado no tiene área; sigue siendo accesible para usted por propiedad (y para los administradores).
2. **Listar/buscar** — ve sus propios archivos más los archivos cuyo área al momento de la carga es una de sus áreas asignadas actualmente, incluidos los archivos cargados por gerentes de área y usuarios estándar de esas áreas.
3. **Descargar** — descargue archivos de sus áreas gestionadas y sus propios archivos. Los archivos de áreas no gestionadas (por ejemplo, Research) no son visibles y las solicitudes directas por UUID devuelven un 404 genérico.
4. **Eliminar** — puede eliminar sus propios archivos y los archivos de sus áreas gestionadas, incluidos los archivos de los gerentes de área. Tenga cuidado; la eliminación es lógica e inmediata y queda auditada.
5. **Historial de auditoría** — disponible en `/audit/`. Usted ve:
   - sus propios eventos; y
   - eventos de actores cuya instantánea de área del actor (al momento del evento) está en un área que usted gestiona actualmente.
   Filtre por tipo de acción; los resultados están paginados y la autorización se aplica antes del filtrado y la paginación. No ve eventos de administradores o de todo el sistema ni actores de áreas no relacionadas.
6. **Usuarios / Áreas** — no disponible (403).

Si un administrador cambia sus áreas gestionadas, el alcance de archivos y auditoría se actualiza en su siguiente solicitud.

![Historial de auditoría del gerente filtrado a actores de áreas gestionadas y eventos propios](screenshots/08-manager-audit.png)

*Vista de auditoría del gerente con alcance a eventos propios e instantáneas de actores de Operations/Finance (demostración local).*

![Vista de Archivos del gerente](screenshots/07-manager-files.png)

*La vista de Archivos del gerente incluye archivos de sus áreas gestionadas actualmente y archivos propios (demostración local).*

## 6. Administrador

Los administradores tienen acceso a todos los archivos y a la auditoría del sistema, además de la administración de usuarios y áreas. **No existe un sitio de administración de Django** en `/admin/`; use las pantallas de administración de la aplicación.

### 6.1 Archivos y auditoría

- **Archivos** muestra todos los archivos activos de todas las áreas y las cargas sin alcance de gerentes/administradores. Puede descargar y eliminar lógicamente cualquier archivo activo según sea necesario.
- **Auditoría** muestra todos los eventos, incluidas las solicitudes de inicio de sesión fallidas sin actor identificable y los eventos generados por el sistema. Filtre por tipo de acción y pagine. Las filas de auditoría no se pueden editar ni eliminar en la aplicación.
- **Las entradas de auditoría contienen:** marca de tiempo, acción, resultado/motivo, instantánea de identidad del actor (correo electrónico e instantánea del área cuando corresponda), ID/nombre del archivo afectado, IP de origen, ID de solicitud y agente de usuario. Nunca se registran contraseñas, ID de sesión, tokens ni contenido de archivos.

![Historial de auditoría del administrador](screenshots/10-admin-audit.png)

*Historial de auditoría del administrador con todos los eventos y columnas de instantáneas (demostración local).*

![Vista de Archivos del administrador](screenshots/09-admin-files.png)

*Vista de Archivos del administrador de todas las áreas y cargas sin alcance (demostración local).*

### 6.2 Gestionar usuarios

Elija **Usuarios** en la barra de navegación (`/manage/users/`).

- La lista muestra correo electrónico, rol, estado activo, área principal y áreas gestionadas, con paginación.
- Botón **Crear usuario** (`/manage/users/new/`):
  - El correo electrónico debe ser único sin distinguir mayúsculas de minúsculas. Los espacios al inicio y al final se normalizan.
  - Elija exactamente un rol:
    - `Usuario estándar` — debe tener un área principal activa.
    - `Gerente de área` — debe tener un área principal activa.
    - `Gerente` — sin área principal; debe estar asignado a al menos un área para el uso operativo normal.
    - `Administrador` — sin área principal.
  - Proporcione una contraseña inicial segura a través del formulario; las contraseñas se almacenan como hashes Argon2id y nunca se muestran en auditoría ni en registros.
  - Las áreas inactivas y las selecciones de área obsoletas o desactualizadas se rechazan. Actualice o recargue el formulario si otro administrador cambió un área.
- **Editar** en una fila de usuario (`/manage/users/<id>/edit/`):
  - Cambie correo electrónico, rol, área principal, áreas gestionadas, estado activo o contraseña.
  - Las combinaciones de rol/área se validan como se indicó anteriormente; un gerente debe conservar al menos un área gestionada cuando corresponda.
  - Si desactiva un usuario, su siguiente solicitud protegida se rechaza de inmediato, aunque todavía tenga una sesión de navegador. Sus archivos y su historial de auditoría permanecen.
  - **Autoprotección:** no puede cambiar su propio rol ni desactivar su propia cuenta. El formulario/acción se bloquea en el servidor.
  - **Último administrador:** el último administrador activo no puede ser desactivado ni degradado. Cree o conserve otro administrador activo antes de cambiar al actual.
- Cambiar el área/rol de un usuario o sus áreas gestionadas surte efecto en la siguiente solicitud de ese usuario. Los archivos existentes conservan su área al momento de la carga.

![Formulario de edición de usuario del administrador para un gerente](screenshots/12-admin-user-form.png)

*Formulario de edición de usuario para un gerente: rol, área principal, casillas de áreas gestionadas, Activo y cambio de contraseña opcional (demostración local).*

![Lista de usuarios del administrador](screenshots/11-admin-users.png)

*Lista de usuarios con roles, áreas principales, áreas gestionadas y estado activo (demostración local).*

### 6.3 Gestionar áreas

Elija **Áreas** en la barra de navegación (`/manage/areas/`).

- La lista muestra cada área, su estado activo y los recuentos de asignaciones.
- **Crear área** (`/manage/areas/new/`): los nombres se recortan; los duplicados se rechazan sin distinguir mayúsculas de minúsculas. Las áreas nuevas están activas de forma predeterminada a menos que se desmarque la casilla Activo.
- **Editar área** (`/manage/areas/<id>/edit/`): cambiar nombre, activar o desactivar.
- **Protección contra desactivación:** un área no se puede desactivar mientras algún usuario estándar activo o gerente de área la tenga como área principal. Reasigne o desactive primero a esos usuarios. Las asignaciones de áreas gestionadas de los gerentes son de muchos a muchos; las áreas pueden tener varios gerentes.
- Las áreas inactivas no se pueden asignar como nueva área principal o área gestionada; los archivos históricos y los registros de auditoría permanecen intactos. Las asignaciones activas existentes no se mueven silenciosamente a otro lugar.

![Lista de áreas del administrador](screenshots/13-admin-areas.png)

*Lista de áreas con indicadores de activo y recuentos de asignaciones (demostración local).*

## 7. Recordatorios de privacidad y uso seguro

- Utilice solo documentos, nombres y áreas ficticios; no cargue archivos personales o de la empresa reales ni contenido confidencial protegido con contraseña.
- Descargue y maneje los documentos de prueba de forma responsable; no comparta contraseñas de cuentas de demostración en tickets, chat ni capturas de pantalla.
- Informe de inmediato al coordinador de la evaluación cualquier sospecha de acceso no autorizado, errores de certificado, visibilidad inesperada de archivos o autorización defectuosa.
- El operador mantiene la disponibilidad durante la evaluación; no intente acciones administrativas destructivas (por ejemplo, desactivar cuentas necesarias para la revisión, eliminar la evidencia de prueba restante o ejecutar `terraform destroy`).
