# Lista de verificación de humo basada en roles de ADMOSA

Use esta lista después de cada despliegue que modifique el comportamiento de la aplicación, la autorización, la configuración o las dependencias, y como mínimo una vez antes de la evaluación. Complementa las verificaciones automáticas de `scripts/smoke-test.sh`; el script de humo no se autentica ni modifica datos.

**Registro de ejecución**

| Campo | Valor |
|---|---|
| URL del entorno | `https://<domain>` |
| Fecha / probador | |
| Commit desplegado / etiqueta de imagen | |
| Respaldo tomado antes de las pruebas | Sí / No |
| Resultado | Aprobado / Fallido / Bloqueado |

## 0. Precondiciones y artefactos de prueba

- [ ] `scripts/smoke-test.sh https://<domain>` pasa.
- [ ] El certificado HTTPS es válido en un navegador normal (sin advertencia para omitir).
- [ ] Las credenciales de demostración se entregaron por un canal seguro, no se comprometieron ni se pegaron en tickets/registros.
- [ ] Existen los datos sembrados: áreas **Operations**, **Finance**, **Research**; usuarios `demo.standard`, `demo.areamanager`, `demo.finance`, `demo.manager`, `demo.admin` (todos `@example.test`).
- [ ] Prepare documentos de prueba ficticios localmente:
  - `smoke.pdf` — PDF pequeño válido.
  - `smoke.png` — PNG pequeño válido.
  - `smoke.jpg` — JPEG pequeño válido.
  - `not-a-pdf.pdf` — archivo de texto renombrado con extensión `.pdf` (debe ser rechazado por la firma de contenido).
  - `script.html` — extensión/tipo no permitido (debe ser rechazado).
  - `over-20mb.pdf` — si es práctico generarlo, un archivo similar a PDF de más de 20 MB (debe ser rechazado; no cargue datos personales reales).
- [ ] Hay disponibles herramientas de desarrollo del navegador o captura de red para inspeccionar redirecciones, códigos de estado y encabezados de respuesta.
- [ ] Use solo nombres/contenido ficticios. Tenga en cuenta que las cargas/descargas/eliminaciones son mutaciones impredecibles de prueba; no ejecute comprobaciones destructivas sobre cuentas de evaluación que se necesiten más adelante sin un plan para restaurar desde un respaldo.

## 1. Verificaciones de autenticación y sesión

- [ ] `GET /files/`, `/manage/users/`, `/manage/areas/` y `/audit/` sin autenticación redirigen a `/accounts/login/` (302) y no devuelven contenido protegido.
- [ ] La página de inicio de sesión muestra campos de correo/contraseña y no muestra contraseñas, trazas de pila ni detalles internos.
- [ ] Una contraseña inválida para `demo.standard@example.test` muestra un error genérico (mismo texto que un correo desconocido), devuelve HTTP 200 y registra un evento de auditoría de inicio de sesión fallido visible después para el administrador.
- [ ] Cinco fallos consecutivos para el mismo correo normalizado e IP de cliente activan una respuesta limitada (HTTP 429 con `Retry-After`) sin revelar si la cuenta existe. No bloquee cuentas necesarias inmediatamente antes de una revisión a menos que espere el periodo de enfriamiento o use una cuenta de prueba dedicada.
- [ ] Un inicio de sesión exitoso con `demo.standard@example.test` redirige a `/files/` e inicia una sesión; la cookie de sesión es `Secure`, `HttpOnly` y `SameSite=Lax` en producción.
- [ ] Opcional: el ID de sesión cambia después de iniciar sesión (rotación) y reproducir la sesión previa al inicio no otorga acceso después de cerrar sesión.
- [ ] Cerrar sesión (`POST /accounts/logout/` con token CSRF) destruye la sesión y vuelve al inicio de sesión; la navegación hacia atrás no expone páginas protegidas.
- [ ] Comprobación opcional de usuario deshabilitado (restaurar después): el administrador desactiva un usuario estándar de prueba; la sesión de navegador existente de ese usuario se rechaza en su siguiente solicitud protegida y no puede iniciar sesión. Si prueba con un usuario sembrado, reactívelo inmediatamente después.

## 2. Usuario estándar (`demo.standard@example.test`, Operations)

Alcance esperado de archivos: solo archivos propios. Sin acceso a auditoría/administración.

- [ ] `/files/` muestra solo los archivos cargados por este usuario.
- [ ] Cargue `smoke.pdf`, `smoke.png` y `smoke.jpg`; cada uno tiene éxito y aparece en el listado (el más reciente primero).
- [ ] Cargue `not-a-pdf.pdf`; se rechaza con un mensaje comprensible para el usuario (desajuste de contenido); no aparece ningún registro/objeto.
- [ ] Cargue `script.html`; se rechaza (los tipos permitidos son solo PDF/PNG/JPEG).
- [ ] Si se generó, cargue `over-20mb.pdf`; se rechaza con el mensaje del límite de 20 MB.
- [ ] Rechace un archivo vacío y un nombre de archivo con separadores de ruta si prueba casos límite.
- [ ] Descargue un archivo cargado: la respuesta se transmite por `/files/<uuid>/download/`, tiene disposición de adjunto, `nosniff`, tipo de contenido/bytes correctos; no aparece ninguna URL/clave S3/URL prefirmada en el HTML, encabezados o solicitudes de red del navegador hacia S3.
- [ ] Buscar por una subcadena del nombre de un archivo cargado devuelve los archivos coincidentes; la búsqueda no distingue mayúsculas; los espacios al inicio y al final se recortan. Buscar por el nombre de archivo de otro usuario no devuelve filas protegidas.
- [ ] La paginación del listado funciona cuando hay más de 20 archivos visibles; los conteos/búsquedas operan solo sobre filas autorizadas.
- [ ] Elimine un archivo propio cargado mediante el formulario de confirmación; desaparece del listado activo y la descarga devuelve 404 genérico. El comportamiento de eliminación lógica de metadatos se describe en auditoría.
- [ ] Intente descargar directamente el UUID de un archivo eliminado: HTTP 404 (misma página genérica que inexistente/fuera de alcance).
- [ ] Intente descargar directamente y enviar POST de eliminación directa del UUID de un archivo de Finance (obtenido del usuario de prueba de Finance o del flujo de siembra): HTTP 404; no se filtra contenido ni información de existencia del archivo.
- [ ] Abra `/audit/`: HTTP 403.
- [ ] Abra `/manage/users/` y `/manage/areas/`: HTTP 403.
- [ ] La auditoría confirma después que la carga/descarga/eliminación exitosa y los intentos denegados de otro alcance se registraron con este actor.

## 3. Usuario estándar en otra área (`demo.finance@example.test`, Finance)

- [ ] `/files/` muestra solo los archivos propios de este usuario, no el archivo del usuario estándar de Operations ni archivos del gerente/gerente de área de Operations.
- [ ] Cargue un PDF ficticio de Finance y descárguelo correctamente.
- [ ] Solicite directamente la descarga y el POST de eliminación del archivo del usuario estándar de Operations: 404 genérico; sin contenido expuesto.
- [ ] Confirme que `/audit/`, `/manage/users/` y `/manage/areas/` devuelven 403.
- [ ] Confirme que este archivo de Finance es visible para `demo.manager` (gerente de Finance y Operations) y para el administrador, como se verifica a continuación.

## 4. Gerente de área (`demo.areamanager@example.test`, Operations)

Alcance esperado de archivos: archivos propios más archivos de usuarios estándar de Operations. Puede descargar esos archivos; puede eliminar solo archivos propios. Sin acceso a auditoría/administración.

- [ ] `/files/` muestra cargas propias más archivos de usuarios estándar de Operations; no muestra archivos de Finance ni archivos globales de administrador/gerente.
- [ ] Cargue un PDF ficticio del gerente de área; aparece y se puede descargar.
- [ ] Descargue correctamente el archivo de Operations de `demo.standard` mediante Django; sin URL directa de S3.
- [ ] No se muestra control de eliminación para el archivo de `demo.standard`. El POST directo a `/files/<standard-file-uuid>/delete/` devuelve 404 genérico y **no** elimina lógicamente el archivo; verifique que el archivo siga siendo descargable por el propietario estándar.
- [ ] Elimine el archivo propio cargado por el gerente de área; tiene éxito.
- [ ] Descarga/POST de eliminación directa de UUID de archivos anónimos o de Finance: 404 genérico.
- [ ] `/audit/` devuelve 403 (los gerentes de área no tienen acceso al historial de auditoría en esta línea base).
- [ ] `/manage/users/` y `/manage/areas/` devuelven 403.
- [ ] Confirme que el intento denegado contra un archivo de usuario estándar (registro existente) aparece en la auditoría del administrador como eliminación/descarga denegada.

## 5. Gerente (`demo.manager@example.test`; gestiona Operations y Finance)

Alcance esperado de archivos: archivos propios más archivos de las áreas gestionadas actualmente asignadas, incluidos los archivos de los gerentes de área de esas áreas. Puede descargar y eliminar archivos dentro de las áreas gestionadas. Alcance de auditoría: eventos propios más actores cuya área de instantánea está en áreas gestionadas. Sin pantallas de administración.

- [ ] `/files/` muestra archivos propios y archivos de Operations y Finance, incluido el archivo de Operations del gerente de área y los archivos de ambos usuarios estándar; no muestra archivos fuera de las áreas gestionadas (por ejemplo, un archivo del área Research o un archivo no relacionado de gerente/administrador que no sea propiedad de este gerente).
- [ ] Descargue un archivo de área gestionada de un usuario estándar y el archivo de Operations del gerente de área; ambos tienen éxito mediante Django.
- [ ] Elimine un archivo de prueba de un usuario estándar de Operations o Finance; se elimina lógicamente. Use un archivo de prueba dedicado, no el único archivo de evidencia.
- [ ] Descarga/POST de eliminación directa de un archivo fuera de las áreas gestionadas (por ejemplo, un archivo estándar de Research creado para la prueba): 404 genérico y sin filtración de contenido.
- [ ] La auditoría `/audit/` devuelve 200; incluye los eventos propios del gerente y eventos con instantáneas de área de actor en Operations/Finance (incluidos usuarios estándar y gerentes de área de allí). **No** muestra eventos de usuarios estándar/gerentes de área de áreas no relacionadas ni eventos de administrador/sistema sin una instantánea de área de actor permitida.
- [ ] El filtro por tipo de acción funciona y los valores de acción inválidos devuelven HTTP 400 sin detalles internos sensibles.
- [ ] La paginación funciona con 20 eventos por página; la autorización se aplica antes del filtrado/paginación.
- [ ] `/manage/users/` y `/manage/areas/` devuelven 403.
- [ ] Opcional: el administrador cambia las áreas gestionadas del gerente (quita Finance, guarda); en la siguiente solicitud el gerente ya no ve archivos de Finance ni eventos de auditoría de actores de Finance. Restaure la asignación después.

## 6. Administrador (`demo.admin@example.test`)

Esperado: todos los archivos, todo el historial de auditoría, administración de usuarios y áreas. No hay sitio Django Admin montado.

- [ ] `/files/` muestra todos los archivos activos de todas las áreas y archivos sin alcance de gerente/administrador, incluidos los de ambos usuarios estándar y el del gerente de área.
- [ ] La descarga y la eliminación lógica funcionan para archivos de todos los alcances (use archivos de prueba).
- [ ] `/audit/` devuelve 200 e incluye todos los eventos, incluidos inicios de sesión fallidos sin actor y eventos del sistema; el filtro y la paginación funcionan.
- [ ] `/manage/users/` lista usuarios, roles, estado activo, áreas y áreas gestionadas con paginación.
- [ ] Cree un usuario ficticio (por ejemplo, estándar en Research); la validación rechaza área principal faltante, combinaciones incorrectas de rol/área, correo duplicado sin distinguir mayúsculas y asignación de área inactiva con errores comprensibles.
- [ ] Edite un usuario, cambie rol y asignaciones (por ejemplo, gerente requiere al menos un área gestionada; no gerente rechaza áreas gestionadas); los cambios se reflejan en el listado.
- [ ] Intente editar el rol del propio administrador que inició sesión: bloqueado con un error; intente desactivar la propia cuenta: bloqueado. El administrador permanece activo.
- [ ] Protección del último administrador activo: cree un segundo administrador activo, desactive el primero y luego intente desactivar o degradar al administrador activo restante; bloqueado con un error. Restaure un administrador activo antes de terminar.
- [ ] La desactivación surte efecto en la siguiente solicitud protegida del objetivo incluso con una sesión abierta; reactive si la cuenta es necesaria para la evaluación.
- [ ] `/manage/areas/` lista conteos y asignaciones.
- [ ] Intente desactivar Operations o Finance mientras usuarios estándar/gerentes de área activos tengan esa área principal: bloqueado con el error de desactivación de área.
- [ ] Cree un área nueva; se rechaza el nombre duplicado sin distinguir mayúsculas; el comportamiento de recorte de espacios es correcto.
- [ ] Desactive Research si no tiene usuarios activos con área principal allí (después de mover/desactivar cualquier usuario de prueba temporal); la desactivación tiene éxito. Reactívela después si es necesaria para la evaluación o deje documentado el estado de prueba.
- [ ] Asigne/retire áreas de gerente mediante la edición del gerente; asegúrese de que las áreas inactivas no se puedan asignar como nuevas a gerentes ni como áreas principales a usuarios estándar/gerentes de área.
- [ ] Las URLs de administración sin autenticación redirigen al inicio de sesión; estándar/gerente/gerente de área obtienen 403.

## 7. Verificaciones de cambio de área y archivos históricos (opcionales pero de alto valor)

- [ ] El administrador cambia el área principal de un usuario estándar de Operations a Finance (o a un usuario de prueba dedicado); los archivos cargados antes del cambio siguen asociados al área original para autorización y metadatos.
- [ ] Verifique que el gerente del área nueva no pueda ver un archivo antiguo de Operations después del cambio; la visibilidad del gerente de Operations/administrador refleja la instantánea del área al momento de la carga.
- [ ] Restaure el área del usuario de prueba después si es necesario.

## 8. Salud, encabezados y observabilidad

- [ ] `GET /healthz` devuelve HTTP 200 y JSON con verificaciones de base de datos y almacenamiento `ok`; el contenido no requiere autenticación y no expone secretos/rutas internas.
- [ ] Los encabezados de respuesta incluyen Content-Security-Policy, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` y ningún banner de servidor de Caddy/Gunicorn.
- [ ] El HTTP simple al nombre de host público redirige a HTTPS (Caddy) y la configuración de producción aplica HTTPS.
- [ ] Si HSTS se habilitó después de la verificación, aparece `Strict-Transport-Security` con el max-age documentado; si aún no se habilitó, confirme que esa decisión quedó registrada.
- [ ] CloudWatch `/admosa/demo/web` y `/admosa/demo/proxy` reciben nuevos eventos con ID de solicitudes; los registros no contienen contraseñas, cookies, ID de sesión, encabezados, bytes de archivos ni claves S3.
- [ ] CloudWatch `/admosa/demo/host` recibe líneas de registro de bootstrap/respaldo después de la actividad.
- [ ] Dispares o verifique al menos una ruta de métrica de alarma (por ejemplo, que exista la métrica de CPU en el espacio de nombres `ADMOSA/admosa-demo`); las notificaciones funcionan si se configuraron acciones SNS.
- [ ] Verifique `backup-db.sh` manualmente o inspeccione el último objeto programado en `database-backups/`; el objeto está cifrado con SSE y es solo del propietario.
- [ ] Verifique el procedimiento de restauración en una base de datos nueva al menos una vez (consulte la guía de operaciones) y registre el resultado; no sobrescriba la base de datos activa.

## 9. Aprobación final

- [ ] Todos los fallos tienen incidencia/responsable/severidad; no queda ningún fallo sin resolver de autorización, exposición de secretos o acceso de otro alcance.
- [ ] Los artefactos/cuentas de prueba están en un estado aceptable para la evaluación (o restaurados mediante el proceso documentado).
- [ ] Los resultados de la lista están registrados en el registro de ejecución anterior.
