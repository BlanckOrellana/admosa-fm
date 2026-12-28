# Guía de operaciones de ADMOSA

Esta guía cubre el aprovisionamiento inicial de AWS, el despliegue, la verificación, el respaldo y la recuperación, la reversión, el monitoreo, la habilitación de HSTS y la solución de problemas para el entorno de demostración de un solo host.

La infraestructura de demostración fue aplicada en AWS (`us-east-2`) y el entorno público se verificó el 28 de diciembre de 2026 (HTTPS, prueba de humo, HSTS, respaldo/restauración y observabilidad). Los comandos siguientes documentan el procedimiento reproducible para esa cuenta y para aprovisionar otro entorno; deben ser ejecutados por un operador con los permisos de AWS requeridos.

## 1. Arquitectura de despliegue y límites de seguridad

```text
Bucket dedicado de estado de Terraform (versionado, SSE, privado)
  └── estado de demo + tabla de bloqueo DynamoDB

VPC (una AZ, subred pública) + Internet Gateway + Endpoint de puerta de enlace S3
  └── Host EC2 Ubuntu 24.04 con IP elástica
        ├── Docker Compose
        │     ├── proxy: Caddy 2.8.4 (solo 80/443)
        │     ├── web: Django/Gunicorn (solo interno)
        │     └── db: PostgreSQL 16 (solo interno, volumen respaldado por EBS)
        ├── SSM Agent (administración, sin SSH)
        └── CloudWatch Agent (registros de host/respaldo + métricas de disco/memoria)

Bucket S3 privado
  ├── objects/             archivos de la aplicación (retenidos; sin política de eliminación)
  ├── database-backups/    respaldos pg_dump, ciclo de vida de 30 días
  └── deployment/          compose/Caddy/scripts sincronizados por SSM
```

Límites y supuestos:

- Un solo host y un solo contenedor PostgreSQL; sin alta disponibilidad.
- Entrada del grupo de seguridad: solo TCP 80 y 443. Sin entrada SSH, de base de datos ni de Gunicorn.
- Sin claves de AWS estáticas en GitHub, imágenes de aplicación ni Compose. EC2 usa su rol de instancia; GitHub usa OIDC.
- Ningún valor secreto se almacena en variables de Terraform, estado de Terraform, user data ni `config.env`.
- Objetivo de respaldo diario de base de datos: RPO de 24 horas, retención de 30 días. La persistencia de EBS no es un respaldo.
- La política del bucket niega el acceso a `objects/*` a roles que no sean la aplicación; la eliminación/retención de objetos no se expone a través de la aplicación.
- El nombre de host público debe apuntar a la IP elástica antes de que Caddy pueda emitir un certificado. HSTS está deshabilitado de forma predeterminada hasta verificar HTTPS; en la demo desplegada se habilitó `DJANGO_SECURE_HSTS_SECONDS=3600` tras verificar el certificado y la prueba de humo.

## 2. Requisitos previos

- Cuenta de AWS y credenciales con permiso para bootstrap/apply de la infraestructura de demostración y los parámetros SSM.
- Terraform `1.9.8` (exacto) y proveedor de AWS `5.82.2` (fijado; los archivos de bloqueo están comprometidos).
- AWS CLI v2 y (para acceso interactivo a shell) el complemento AWS Session Manager.
- Un repositorio de GitHub con este proyecto, con una rama `main` protegida y Actions habilitado.
- Un dominio o subdominio que se pueda orientar a una IP elástica, preferiblemente un dominio real. Un nombre de host `sslip.io` es solo una alternativa temporal.
- Opcional: un tema SNS y suscripciones si se desean notificaciones de alarmas.
- Conciencia de costos: consulte [Estimación de costos](#12-estimación-de-costos).

## 3. Inicializar el estado de Terraform (bootstrap)

El estado de bootstrap es local respecto de esta configuración inicial porque el bucket de estado y la tabla de bloqueo aún no existen. No comprometa sus archivos de estado.

```bash
cd infrastructure/bootstrap
terraform init
terraform validate
terraform plan \
  -var="state_bucket_name=<globally-unique-state-bucket>" \
  -var="lock_table_name=admosa-terraform-locks" \
  -out=bootstrap.tfplan
terraform apply bootstrap.tfplan
```

Registre las salidas:

```bash
terraform output state_bucket_name
terraform output lock_table_name
```

La configuración de bootstrap crea:

- Bucket S3 de estado con versionado, SSE-S3, Block Public Access, BucketOwnerEnforced, política de bucket solo TLS y `prevent_destroy`.
- Tabla de bloqueo DynamoDB (`LockID`, bajo demanda, cifrada, protección contra eliminación y `prevent_destroy`).

Mantenga los archivos de estado de bootstrap fuera de línea o en una ubicación protegida por separado.

## 4. Configurar y aplicar el entorno de demostración

### 4.1 Elección de DNS

Preferido: elija un dominio o subdominio que controle, por ejemplo `admosa.example.com`, y planifique crear un registro A que apunte a la IP elástica después del primer apply.

Alternativa temporal cuando no hay dominio disponible: `sslip.io` deriva un nombre de host a partir de la IP elástica reemplazando los puntos por guiones (por ejemplo `203-0-113-10.sslip.io`). Con `use_sslip_domain = true`, Terraform crea primero la EIP y deriva el hostname en el mismo apply, por lo que no requiere un segundo apply ni reemplaza la instancia. No cree un registro DNS; use `terraform output public_domain` para configurar `PUBLIC_DOMAIN` en GitHub. Como el hostname queda embebido en el user data y la instancia/EIP tienen `prevent_destroy`, cambiar más tarde a un dominio real requiere un cambio deliberado de Terraform. Trate esta ruta como temporal y no de producción; `sslip.io` comparte límites de emisión ACME con otros usuarios.

### 4.2 Configuración de Terraform

```bash
cd infrastructure/environments/demo
cp backend.tf.example backend.tf
cp terraform.tfvars.example terraform.tfvars
```

Edite `backend.tf` usando las salidas de bootstrap:

```hcl
terraform {
  backend "s3" {
    bucket         = "<state bucket from bootstrap>"
    key            = "admosa/demo/terraform.tfstate"
    region         = "us-east-2"
    encrypt        = true
    dynamodb_table = "admosa-terraform-locks"
  }
}
```

Edite `terraform.tfvars`; como mínimo configure:

- `aws_region` (predeterminado y fijado en `us-east-2`)
- `project_name` (predeterminado `admosa`) y `environment` (predeterminado `demo`)
- `use_sslip_domain` (`true` para el hostname temporal derivado de la EIP) o `domain` (nombre de host público, sin esquema; requerido cuando `use_sslip_domain` es `false`)
- `bucket_name` (bucket S3 privado único globalmente; también se usa para archivos, respaldos y activos de despliegue)
- `github_repository` (`owner/repository` permitido por el rol de despliegue), `github_owner_id` y `github_repository_id` (IDs numéricos inmutables de GitHub; consulte `gh api repos/<owner>/<repo> --jq '{id, owner_id: .owner.id}'`)
- `github_oidc_provider_arn` opcional (configure el ARN de un proveedor OIDC de GitHub existente si ya existe uno en la cuenta; de lo contrario déjelo null y Terraform creará uno)
- `instance_type` opcional (predeterminado `t3.small`), `ami_id` (null selecciona la última Canonical Ubuntu 24.04), `ssm_parameter_prefix` (predeterminado `/admosa/demo`), `alarm_actions` (ARN de temas SNS)

No comprometa `backend.tf`, `terraform.tfvars`, `.terraform/`, planes ni estado.

```bash
# Ejecutar desde la raíz del repositorio para la verificación de formato:
terraform fmt -check -recursive infrastructure

cd infrastructure/environments/demo
terraform init
terraform validate
terraform plan -out=demo.tfplan
# Revisar el plan antes de aplicar.
terraform apply demo.tfplan
```

Salidas importantes:

```bash
terraform output public_ip
terraform output public_domain
terraform output public_url
terraform output instance_id
terraform output ecr_repository_url
terraform output github_deploy_role_arn
terraform output github_oidc_provider_arn
terraform output files_bucket_name
terraform output ssm_parameter_prefix
terraform output web_log_group_name
terraform output proxy_log_group_name
terraform output host_log_group_name
terraform output cloudwatch_alarm_names
```

### 4.3 DNS

Cree un registro A para `domain` que apunte a `public_ip`. No use un CNAME para el apex a menos que su proveedor de DNS admita ALIAS/ANAME. Espere la propagación de DNS:

```bash
dig +short <domain>
```

Caddy obtendrá y renovará un certificado de Let's Encrypt después de que el DNS resuelva y los puertos 80/443 sean alcanzables, y después de que los contenedores de la aplicación se inicien.

### 4.4 Alternativa temporal `sslip.io`

Si no hay dominio disponible:

1. Configure `use_sslip_domain = true` en `terraform.tfvars` y omita `domain`.
2. Ejecute `terraform init`, `validate`, `plan` y `apply` normalmente. Terraform crea primero la EIP y deriva el hostname `<ip-elástica-con-guiones>.sslip.io` en el mismo apply, usándolo en user data, Caddy y Django.
3. Lea `terraform output public_domain` y use ese valor para `PUBLIC_DOMAIN` en GitHub. No hay un segundo apply ni reemplazo de instancia.
4. Verifique la resolución con `dig +short <public_domain>`. Debe devolver `public_ip`. No cree un registro DNS manual.
5. Documente el nombre de host como temporal en las notas de evaluación. No lo trate como una titularidad de producción.

## 5. Crear parámetros SSM SecureString

La aplicación los obtiene al momento del despliegue mediante el rol de instancia de EC2. Cree los cuatro antes del primer despliegue de GitHub. Los nombres son relativos a `ssm_parameter_prefix` (predeterminado `/admosa/demo`):

- `django_secret_key`
- `postgres_password`
- `demo_user_password`
- `demo_admin_password`

Ejemplo con AWS CLI (ejecutar desde una estación de trabajo de operador; evite poner valores secretos reales en el historial de shell):

```bash
export AWS_REGION=us-east-2
export PREFIX=/admosa/demo

# Generación de ejemplo; capture o entregue de forma segura.
DJANGO_SECRET="$(openssl rand -base64 48)"
aws ssm put-parameter --region "$AWS_REGION" --name "$PREFIX/django_secret_key" \
  --type SecureString --value "$DJANGO_SECRET" --overwrite
unset DJANGO_SECRET

read -rsp "Contraseña de la aplicación PostgreSQL: " PG_PASS; echo
aws ssm put-parameter --region "$AWS_REGION" --name "$PREFIX/postgres_password" \
  --type SecureString --value "$PG_PASS" --overwrite
unset PG_PASS

read -rsp "Contraseña del usuario de demostración (12+ caracteres, no común/numérica): " USER_PASS; echo
aws ssm put-parameter --region "$AWS_REGION" --name "$PREFIX/demo_user_password" \
  --type SecureString --value "$USER_PASS" --overwrite
unset USER_PASS

read -rsp "Contraseña del administrador de demostración (12+ caracteres, no común/numérica): " ADMIN_PASS; echo
aws ssm put-parameter --region "$AWS_REGION" --name "$PREFIX/demo_admin_password" \
  --type SecureString --value "$ADMIN_PASS" --overwrite
unset ADMIN_PASS
```

Verifique solo metadatos, no valores:

```bash
aws ssm get-parameters-by-path --region us-east-2 --path "$PREFIX" \
  --query 'Parameters[].{Name:Name,Type:Type}' --output table
```

No coloque valores secretos en Terraform, user data, Git, variables de GitHub, gestores de incidencias ni chat. Entregue las credenciales a los evaluadores a través de un canal seguro acordado. Rotar la contraseña de PostgreSQL requiere cambiar también la contraseña del rol de base de datos y el parámetro SSM; de lo contrario los nuevos contenedores no podrán autenticarse.

## 6. Configurar el despliegue de GitHub Actions

El trabajo de despliegue se ejecuta solo en pushes a `main`. Asume `AWS_DEPLOY_ROLE_ARN` mediante OIDC de GitHub; no se almacenan claves de AWS de larga duración.

### 6.1 Variables de repositorio o entorno

Cree un entorno de GitHub llamado `demo` (recomendado: agregar revisores obligatorios para una aprobación similar a producción) y configure estas variables usando salidas de Terraform:

| Variable de GitHub | Valor |
|---|---|
| `AWS_REGION` | `us-east-2` |
| `AWS_DEPLOY_ROLE_ARN` | `terraform output github_deploy_role_arn` |
| `ECR_REPOSITORY_URL` | `terraform output ecr_repository_url` |
| `DEPLOY_BUCKET_NAME` | `terraform output files_bucket_name` |
| `AWS_INSTANCE_ID` | `terraform output instance_id` |
| `PUBLIC_DOMAIN` | `terraform output public_domain` (sin esquema) |

Estos valores no son secretos, pero deben limitarse al entorno/repositorio.

### 6.2 Confianza OIDC de GitHub

El módulo de identidad de Terraform crea un proveedor OIDC de GitHub si `github_oidc_provider_arn` es null, más un rol de despliegue cuya política de confianza se restringe a:

- `aud` = `sts.amazonaws.com`
- `sub` = `repo:<owner>@<github_owner_id>/<repository>@<github_repository_id>:environment:<environment>`

El rol solo puede enviar imágenes al repositorio ECR de la aplicación, escribir solo en `deployment/*` dentro del bucket de despliegue, enviar comandos `AWS-RunShellScript` a instancias etiquetadas con el proyecto/entorno y leer el estado de invocación de comandos. No puede leer archivos de aplicación ni respaldos de base de datos.

Proteja `main` y exija revisión de pull request; el flujo de trabajo no está configurado para despliegue por pull request.

### 6.3 Variables opcionales del flujo de plan de Terraform

El flujo de trabajo manual `Terraform` (`workflow_dispatch`) ejecuta `terraform fmt`, validación y un trabajo `plan` de AWS. Requiere un rol existente confiado por OIDC de GitHub (por ejemplo, un rol de plan administrado por separado) y variables en el entorno `infrastructure`:

- `AWS_REGION=us-east-2`, `PROJECT_NAME`, `ENVIRONMENT`, `PUBLIC_DOMAIN`
- `DEPLOY_BUCKET_NAME`, `SSM_PARAMETER_PREFIX`, `INSTANCE_TYPE`
- `TERRAFORM_PLAN_ROLE_ARN`, `TF_STATE_BUCKET`, `TF_STATE_LOCK_TABLE`

El rol de plan debe tener acceso de lectura al bucket de estado S3/tabla de bloqueo DynamoDB y permisos de lectura para los recursos administrados de AWS. No se crea automáticamente; ajuste el flujo de trabajo/política de confianza si su organización usa un proceso de revisión diferente. El trabajo de validación se ejecuta sin credenciales de AWS para pull requests.

## 7. Proceso de despliegue

### 7.1 Despliegue automático en `main`

Después de fusionar a `main` y de que CI tenga éxito:

1. Compile `application/Dockerfile` y envíe `ECR_REPOSITORY_URL:<commit-sha>` (etiqueta inmutable).
2. Cargue los archivos de Compose, Caddyfile y scripts a `s3://<bucket>/deployment/`.
3. Envíe un comando SSM `AWS-RunShellScript` a la instancia EC2 etiquetada. El comando:
   - sincroniza los activos de despliegue a `/opt/admosa/deploy/`,
   - hace ejecutables los scripts,
   - ejecuta `/opt/admosa/deploy/scripts/deploy.sh <immutable-image-uri>`.
4. `deploy.sh` obtiene los cuatro secretos SSM en el entorno de su proceso, inicia sesión en ECR, descarga la imagen web, inicia `db` y espera su salud, ejecuta un respaldo previo al despliegue de la base de datos, ejecuta `migrate` y `seed_demo` idempotente como contenedores web de un solo uso y luego ejecuta `compose up --wait`.
5. El flujo de trabajo espera el comando SSM y luego ejecuta `scripts/smoke-test.sh https://<domain>` con reintentos mientras Caddy obtiene/renueva TLS y los servicios se estabilizan.

En el host, la URI de imagen anterior conocida como buena se almacena en `/opt/admosa/previous_image`; la URI desplegada se almacena en `/opt/admosa/current_image`. El servicio termina con código distinto de cero ante un fallo, preservando el contenedor anterior en ejecución si la migración/inicio no tiene éxito. Una migración fallida aún puede haber aplicado parcialmente cambios de esquema; use el respaldo tomado antes del despliegue y siga la reversión/recuperación a continuación.

### 7.2 Despliegue o redespliegue manual

Use el entorno protegido y el flujo de trabajo para los cambios normales. Si un operador debe redesplegar la imagen actual después de editar la configuración no secreta del host, use SSM (sin SSH):

```bash
# Ejemplo mediante SSM Run Command; ID de instancia de la salida de Terraform.
aws ssm send-command --region us-east-2 \
  --instance-ids <instance-id> \
  --document-name AWS-RunShellScript \
  --parameters 'commands=["set -eu","IMAGE=$(cat /opt/admosa/current_image)","/opt/admosa/deploy/scripts/deploy.sh \"$IMAGE\""]'
```

No pase secretos en los parámetros del comando SSM. El host los obtiene él mismo de SSM Parameter Store. Evite despliegues concurrentes; el flujo de trabajo y el host único asumen un despliegue a la vez.

### 7.3 Lista de verificación del primer despliegue

- Terraform aplicado correctamente; DNS resuelve a la IP elástica.
- Existen cuatro parámetros SSM SecureString y el rol de EC2 puede leerlos.
- Las variables del entorno de GitHub están configuradas con las salidas exactas de Terraform.
- `main` está protegida y el entorno de despliegue está aprobado.
- Fusione a `main` o dispare el flujo de trabajo principal; monitoree los registros de Actions.
- Verifique `/healthz` y ejecute `scripts/smoke-test.sh https://<domain>`.
- Ejecute las verificaciones basadas en roles en [smoke-test-checklist.md](smoke-test-checklist.md).
- Habilite HSTS solo después de la verificación externa de HTTPS (sección 9).

## 8. Acceso, registros y verificaciones rutinarias

### 8.1 Shell administrativo mediante SSM

No se expone SSH. Use SSM Session Manager:

```bash
aws ssm start-session --region us-east-2 --target <instance-id>
```

En el host:

```bash
cd /opt/admosa/deploy
sudo /opt/admosa/deploy/scripts/deploy.sh "$(cat /opt/admosa/current_image)"  # solo para redesplegar
/opt/admosa/deploy/scripts/compose.sh ps
/opt/admosa/deploy/scripts/compose.sh logs --tail=100 web proxy db
cat /opt/admosa/current_image
cat /opt/admosa/previous_image
```

Los secretos no están en `/opt/admosa/config.env`; no imprima archivos de entorno de contenedores en ejecución.

### 8.2 CloudWatch

Terraform crea grupos de registros con retención de 30 días:

- `/admosa/demo/web` — registros JSON de Gunicorn/Django vía Docker `awslogs`
- `/admosa/demo/proxy` — registros JSON de acceso de Caddy vía Docker `awslogs`
- `/admosa/demo/host` — flujos de CloudWatch Agent para `/var/log/admosa-bootstrap.log` y `/var/log/admosa-backup.log`

```bash
aws logs tail /admosa/demo/web --follow --region us-east-2
aws logs tail /admosa/demo/proxy --follow --region us-east-2
aws logs tail /admosa/demo/host --follow --region us-east-2
```

Los registros incluyen ID de solicitudes y campos estructurados. No registre contraseñas, ID de sesión, cookies, encabezados de autorización, contenido de archivos ni claves de objeto S3. El acceso a CloudWatch debe restringirse a operadores.

### 8.3 Alarmas

Terraform crea alarmas para:

- EC2 `StatusCheckFailed`
- EC2 `CPUUtilization` > 80% sostenido
- Utilización de disco del CloudWatch Agent > 85% (raíz `/`, ext4 esperado)
- Utilización de memoria del CloudWatch Agent > 85%

Las acciones de alarma y de OK se configuran solo si se suministra `alarm_actions` (ARN de temas SNS). Sin un tema SNS, inspeccione las alarmas en CloudWatch y configure las notificaciones por separado. Las alarmas de memoria/disco informan `notBreaching` cuando faltan métricas; confirme que el CloudWatch Agent esté ejecutándose y publicando en el espacio de nombres `ADMOSA/admosa-demo` después del arranque. Los reinicios y la salud de los contenedores son visibles mediante `/opt/admosa/deploy/scripts/compose.sh ps`, los registros de CloudWatch y `/healthz`.

## 9. Verificación posterior al despliegue y HSTS

### 9.1 Verificaciones de humo

```bash
scripts/smoke-test.sh https://<domain>
```

Comportamiento esperado:

- `/healthz` devuelve HTTP 200 con `{"status":"ok",...}` y encabezados de seguridad (CSP, nosniff, denegación de marco).
- `/accounts/login/` devuelve HTTP 200 con CSP.
- `/files/` y `/manage/users/` sin autenticación devuelven 302 al inicio de sesión.
- Caddy presenta un certificado confiable (use `curl -I https://<domain>`; no use `-k` como prueba).
- El proxy no expone encabezado `Server`; la redirección HTTPS funciona.

Luego realice la lista manual basada en roles en [smoke-test-checklist.md](smoke-test-checklist.md).

### 9.2 Habilitación de HSTS (solo después de verificar HTTPS)

HSTS es intencionalmente `0` de forma predeterminada para que se pueda verificar el acceso HTTP simple y corregir el certificado antes de que los navegadores fijen HTTPS. En el entorno de demostración desplegado se validó el certificado, la redirección HTTP→HTTPS y la prueba de humo, y se habilitó `DJANGO_SECURE_HSTS_SECONDS=3600` en el host. Habilítelo solo después de confirmar un certificado válido y acceso HTTPS externo:

1. Conéctese mediante SSM Session Manager.
2. Edite `/opt/admosa/config.env` y configure primero `DJANGO_SECURE_HSTS_SECONDS=3600` (valor corto para validación).
3. Redespliegue la imagen inmutable registrada actualmente para que Compose tome el entorno modificado:

   ```bash
   IMAGE="$(cat /opt/admosa/current_image)"
   /opt/admosa/deploy/scripts/deploy.sh "$IMAGE"
   ```

4. Verifique el encabezado por HTTPS: `curl -sSI https://<domain>/ | grep -i strict-transport-security`. Se espera `max-age=3600`.
5. Si se confirma, aumente el valor (por ejemplo `31536000`) y redespliegue de nuevo. HSTS es almacenado en caché por los navegadores durante el max-age; planifique antes de aumentarlo. Esta configuración no habilita `includeSubDomains` ni preload.

## 10. Respaldo y restauración

### 10.1 Respaldo diario de la base de datos

El user data de Terraform instala una entrada cron de root en `/etc/cron.d/admosa-backup`:

```cron
0 2 * * * root /opt/admosa/deploy/scripts/backup-db.sh >> /var/log/admosa-backup.log 2>&1
```

`backup-db.sh`:

1. Carga la configuración del host y obtiene secretos de SSM en el entorno del proceso.
2. Ejecuta `pg_dump --format=custom` en el contenedor `db`, escribiendo en un archivo temporal con modo `077`.
3. Carga el archivo a `s3://<bucket>/database-backups/admosa-<UTC timestamp>.dump` con SSE-S3.
4. Elimina el archivo temporal local y registra solo un mensaje genérico de éxito/fallo.

También se toman respaldos automáticamente antes de cada despliegue después de que la base de datos esté sana. El ciclo de vida de S3 expira los objetos de `database-backups/` después de 30 días (y las versiones no actuales después de 30 días). El rol de la aplicación no puede eliminar un respaldo de base de datos.

Respaldo manual:

```bash
# Mediante SSM Session Manager en el host:
/opt/admosa/deploy/scripts/backup-db.sh
```

Verifique los objetos de respaldo (credenciales AWS del operador):

```bash
aws s3 ls s3://<bucket>/database-backups/ --region us-east-2
```

### 10.2 Restauración en una base de datos nueva (ruta preferida de verificación/recuperación)

El script de restauración nunca sobrescribe una base de datos existente. Valida la clave de respaldo y el nombre de destino, descarga el objeto, crea una base de datos nueva y ejecuta `pg_restore --no-owner --no-privileges`.

```bash
# En el host EC2 mediante SSM Session Manager:
/opt/admosa/deploy/scripts/restore-db.sh \
  database-backups/admosa-20261225T020000Z.dump \
  admosa_restore_20261225
```

Si el destino existe o el respaldo es inválido, termina con código distinto de cero; inspeccione y elimine manualmente cualquier base de datos de restauración parcial antes de reintentar. Después de restaurar, verifique los datos sin modificar el servicio activo, por ejemplo:

```bash
/opt/admosa/deploy/scripts/compose.sh exec db \
  psql -U admosa -d admosa_restore_20261225 -c '\dt'
```

El cambio de tráfico, si es necesario, es una decisión del operador: detenga el tráfico de la aplicación, tome un respaldo final de la base de datos actual, actualice `POSTGRES_DB` en `/opt/admosa/config.env` al nombre de la base restaurada y verificada, y redespliegue la imagen registrada. El `POSTGRES_DB` del contenedor PostgreSQL solo controla la inicialización inicial del clúster; un volumen existente no se sobrescribe. Conserve la base de datos antigua para comparar hasta que se cierre el incidente. Documente la versión del esquema y ejecute las verificaciones de humo después del cambio de tráfico.

### 10.3 Recuperación de archivos

El versionado de S3 está habilitado y la aplicación nunca llama a `DeleteObject`; la eliminación lógica conserva los objetos. Si un operador debe recuperar una versión de objeto sobrescrita o faltante, use un operador privilegiado de AWS para inspeccionar las versiones:

```bash
aws s3api list-object-versions --bucket <bucket> --prefix objects/ --region us-east-2
```

La política del bucket niega explícitamente el acceso a `objects/*` (incluidos Get/Put/Delete) a principales que no sean el rol de la aplicación, así que la recuperación requiere un cambio autorizado de la política del bucket o un flujo controlado del rol de la aplicación. Registre el cambio, restaure solo la versión prevista y restaure la política de inmediato. No exponga claves de objeto ni URLs prefirmadas a los usuarios finales. La demostración no tiene purga automática ni replicación de archivos; los requisitos de producción deben definir replicación y retención según RPO/RTO.

### 10.4 Simulacros de respaldo y restauración

Al menos una vez antes de la aprobación de la evaluación, ejecute un respaldo, restaure en una base de datos nueva como se indicó, verifique las tablas/conteos de filas principales e inicie sesión con datos conocidos, y registre el resultado. No se ha realizado ningún simulacro de restauración en este espacio de trabajo.

## 11. Reversión y respuesta a incidentes

### 11.1 Reversión de la aplicación

`rollback.sh` usa la imagen anterior conocida como buena registrada por el último despliegue exitoso:

```bash
# En el host mediante SSM Session Manager:
/opt/admosa/deploy/scripts/rollback.sh
```

Inicia sesión en ECR, descarga la imagen inmutable anterior, ejecuta `compose up -d --wait`, la registra como actual y mueve la imagen actual anterior a anterior (lo que permite una alternancia controlada). **No** revierte las migraciones de base de datos. Antes de revertir, determine si la imagen anterior es compatible con el esquema actual; si no lo es, restaure el respaldo previo al despliegue en una base de datos nueva y siga el procedimiento de cambio de tráfico. ECR conserva solo las 30 imágenes más recientes; una imagen anterior expirada no se puede descargar.

### 11.2 Despliegue fallido de GitHub

1. Inspeccione el trabajo fallido de Actions y la salida de la invocación del comando SSM.
2. Conéctese por SSM e inspeccione `/opt/admosa/deploy/scripts/compose.sh ps`, `/opt/admosa/deploy/scripts/compose.sh logs web` y `/var/log/admosa-bootstrap.log` o `/var/log/admosa-backup.log` si corresponde.
3. Si el contenedor anterior sigue sirviendo y el esquema es compatible, déjelo en ejecución y corrija hacia adelante. Si la base de datos se migró parcialmente, restaure el respaldo previo al despliegue en una base de datos nueva, verifíquela, cambie el tráfico y despliegue la imagen compatible.
4. Nunca destruya la instancia EC2, el bucket S3, la tabla de estado DynamoDB ni el bucket de estado para recuperarse de un despliegue fallido de la aplicación; `prevent_destroy` y las políticas de respaldo de Terraform existen por una razón.

### 11.3 Fallo del host o de la base de datos

El host único es un punto único de fallo. Recree la infraestructura con Terraform si se pierde el host; oriente el DNS a la nueva IP elástica (o reasocie según el diseño), inicialice SSM, restaure el último respaldo de base de datos en una base de datos nueva, cambie el tráfico, despliegue la imagen registrada y verifique los archivos en S3. La instancia EC2 y la EIP están protegidas por `prevent_destroy`; el reemplazo deliberado requiere un cambio de Terraform aprobado y una revisión del estado.

<a id="12-estimación-de-costos"></a>

## 12. Estimación de costos

Solo es un orden de magnitud aproximado; los precios de AWS varían según la fecha, el uso, los impuestos, el nivel gratuito y los acuerdos de cuenta. Confirme con la Calculadora de precios de AWS antes de comprometerse. Supuestos: una instancia Linux `t3.small` On-Demand, un volumen gp3 de 30 GB, una IPv4 pública/EIP, tráfico de demostración moderado (unos pocos GB de S3, unos pocos GB de registros de CloudWatch al mes), un repositorio ECR con menos de 1 GB almacenado, un bucket S3 de estado, una tabla de bloqueo DynamoDB bajo demanda, tres grupos de registros y cuatro alarmas de CloudWatch. Se excluyen el registro de dominio, ACME, el plan de soporte, impuestos, la transferencia de datos más allá de los límites permitidos y el almacenamiento grande de archivos/respaldos.

| Elemento | Contribución mensual aproximada |
|---|---|
| EC2 `t3.small` (730 horas, On-Demand) | ~$17 |
| EBS gp3 30 GB | ~$2–3 |
| Cargos de IPv4 pública / IP elástica | ~$4 |
| Archivos, respaldos, activos de despliegue y estado en S3 | ~$1–4 |
| Solicitudes S3 y transferencia por internet | normalmente <$1–3 con volumen de demostración |
| Ingesta/almacenamiento de registros y métricas/alarmas de CloudWatch | ~$2–8 según el volumen |
| Almacenamiento en ECR | <$1 |
| Tabla de bloqueo DynamoDB bajo demanda | <$1 |
| Total (sin dominio/impuestos/soporte) | aproximadamente **$27–40/mes** |

Un dominio comprado agrega aproximadamente $10–20/año según el TLD. La ingesta y retención de registros de CloudWatch, la IPv4 pública y la transferencia de datos son los principales factores variables. Producción con HA, RDS, respaldos a escala, WAF o múltiples instancias sería materialmente más costosa y está fuera del alcance de la demostración.

<a id="13-troubleshooting"></a>

## 13. Solución de problemas

| Síntoma | Comprobaciones | Acción probable |
|---|---|---|
| La instancia no aparece en SSM | Salida 443/DNS, perfil de instancia IAM, servicio SSM agent | Espere user data/cloud-init; verifique egreso del SG y rol IAM; registros de cloud-init por consola/serial si es necesario |
| El comando SSM falla antes del despliegue | Salida del comando SSM; `/var/log/admosa-bootstrap.log`; activos faltantes | Confirme que existan los objetos `deployment/*` y el acceso S3 del rol de instancia; vuelva a ejecutar después de que termine el bootstrap |
| `deploy.sh` no puede leer un parámetro SSM | Prefijo/nombres de parámetros, política IAM del rol EC2 | Cree/corrija los cuatro parámetros o la política IAM; nunca pase secretos en la línea de comandos |
| Compose informa variable faltante | La obtención de SSM solo suministra los cuatro secretos; otros valores provienen de `config.env` | Inspeccione `/opt/admosa/config.env` (no secreto) y las salidas de user data generadas por Terraform |
| `web` no está sano / el proxy no inicia | `compose.sh logs web`, `/healthz`, credenciales de AWS, nombre del bucket, host permitido | El healthcheck envía `Host` = primer `DJANGO_ALLOWED_HOSTS` y `X-Forwarded-Proto: https`; corrija el acceso head-bucket de S3, la salud de DB o el dominio |
| Fallo de certificado de Caddy | Registro A de DNS, entrada del SG en puertos 80/443, dominio en el entorno de `Caddyfile`, límites de tasa | Oriente el DNS a la EIP, verifique los puertos, revise los registros de Caddy; evite reintentos agresivos repetidos |
| El inicio de sesión redirige/400 | `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, encabezados reenviados | Asegúrese de que ambos usen los valores públicos `https://<domain>` y que Caddy sobrescriba X-Forwarded-* |
| 502 de Caddy | `compose.sh ps`, salud de web, registros de Gunicorn | Corrija el fallo de salud de web; revise CloudWatch `/admosa/demo/web` |
| Fallan los respaldos | `/var/log/admosa-backup.log`, salud de DB, política del bucket S3/IAM | Ejecute `backup-db.sh` manualmente; verifique los permisos PutObject/multiparte de `database-backups/` y `pg_dump` |
| La restauración se niega | Regex de clave `database-backups/<name>.dump`, nombre de destino en minúsculas, destino existente | Use un nombre nuevo de DB en minúsculas; liste los objetos de respaldo; limpie deliberadamente los destinos parciales |
| Las alarmas no muestran datos | Espacio de nombres/dimensiones de métricas del CloudWatch Agent, IAM `cloudwatch:PutMetricData`, grupo de registros del host | Confirme el servicio del agente y `/opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json`; espacio de nombres esperado `ADMOSA/admosa-demo` |
| Intento de mutación de auditoría | Disparador de PostgreSQL, protecciones del servicio de aplicación | No desactive el disparador; investigue el acceso a base de datos/aplicación; el propietario privilegiado de DB puede eliminar el disparador (riesgo residual) |

## 14. Advertencias de desmantelamiento y datos sensibles

No ejecute `terraform destroy` mientras el entorno público esté en evaluación. Varios recursos usan `prevent_destroy` para reducir la pérdida accidental, y el versionado/ciclo de vida de S3 retiene datos. Si el desmantelamiento se autoriza explícitamente, revise el plan, preserve los requisitos de auditoría/respaldo, elimine `prevent_destroy` solo en un cambio aprobado separado y elimine los secretos SSM solo después de que el entorno ya no sea necesario. Nunca comprometa estado de Terraform, planes, tfvars poblados, archivos `.env`, valores SSM ni credenciales de evaluación.
