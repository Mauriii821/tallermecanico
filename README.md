# Sistema de Administración de Taller Mecánico
**Sistema publicado:** https://mauriii2323.pythonanywhere.com
**Repositorio:** https://github.com/Mauriii821/tallermecanico
Integrantes: Mauricio Rojas, Fabian Andrade y Benjamin Vergara
Proyecto de la **Evaluación Sumativa N°4 – Programación Back-End (TI3041)**, Inacap Curicó.

Es una aplicación web en **Django** (compatible con 4.2 a 5.x) con **Django REST Framework** y **Bootstrap 5** para administrar un taller mecánico. Permite gestionar clientes, vehículos, el catálogo de servicios y el inventario de repuestos, y llevar las órdenes de trabajo desde que el vehículo ingresa hasta que se entrega al cliente.

---

## 1. Funcionalidades por requisito

| Requisito | Dónde está implementado |
|---|---|
| **RF01** Django organizado | Proyecto `tallermecanico` con una app `app`. Hay modelos, formularios, vistas, rutas y plantillas separados, y la navegación usa una barra común (`app/templates/app/base.html`). |
| **RF02** Modelos y relaciones | 7 modelos propios: `Cliente`, `Vehiculo`, `Servicio`, `Repuesto`, `OrdenTrabajo`, `DetalleServicio`, `DetalleRepuesto` (y además `Historial` y `Perfil`). Usan FK, OneToOne y restricciones únicas. Ver sección 3. |
| **RF03** CRUD | Crear, ver, editar y eliminar en clientes, vehículos, servicios, repuestos y órdenes, con mensajes de resultado y confirmación antes de eliminar. |
| **RF04** Validaciones y reglas | RUT chileno con dígito verificador, formato de patente, teléfono, sin duplicados (RUT, patente, código de repuesto, nombre de servicio, correo de usuario). Las reglas de negocio están en `app/logica.py`. |
| **RF05** Autenticación y sesiones | Inicio y cierre de sesión, nombre y rol en la barra, páginas protegidas, redirección al login con `?next=` y expiración de la sesión al cerrar el navegador o a las 8 horas. |
| **RF06** Roles y permisos | 4 roles con grupos de Django: **Administrador**, **Recepcionista**, **Mecánico** y **Cliente**. El cliente entra con su RUT a *Mis órdenes* y solo ve las órdenes de los vehículos registrados a su nombre; su cuenta se crea desde la ficha del cliente. Los permisos se revisan en el servidor con `rol_requerido` y `RolRequeridoMixin` (en `app/roles.py`); si alguien escribe la URL a mano recibe **403**. El administrador asigna roles en *Usuarios*. |
| **RF07** Perfil | Ver y editar datos, cambiar contraseña y ver el rol asignado (*Mi perfil*). |
| **RF08** Dashboard | 4 indicadores calculados desde la base de datos (distintos según el rol), gráfico de órdenes por estado, gráfico de órdenes e ingresos de 6 meses, órdenes recientes, actividad reciente y alerta de stock bajo. |
| **RF09** Búsqueda y filtros | Búsqueda por texto en todos los listados. Filtros por estado, prioridad, mecánico y rango de fechas (órdenes), por marca y antigüedad (vehículos), por stock bajo (repuestos), etc. Hay ordenamiento y paginación. |
| **RF10** Estados | Orden: **Pendiente → En proceso → Finalizada → Entregada** (o **Cancelada**). Los cambios se hacen con botones y respetan el flujo y el rol. |
| **RF11** Reportes | *Reportes* muestra las órdenes con filtros y totales, y las exporta a **PDF, Excel y CSV** con exactamente los mismos datos que aparecen en pantalla. |
| **RF12** Historial | Registra usuario, tipo de operación, fecha y hora, entidad y detalle. El administrador ve todo; los demás roles ven solo sus acciones. |
| **RF13** API REST | DRF con GET y POST en JSON sobre la misma base de datos. Ver sección 6. |
| **RF14** Hosting | Guía para PythonAnywhere en la sección 7. |
| **RF15** Funcionalidad adicional | **Comprobante PDF** de cada orden (ReportLab), **código QR de seguimiento** (el cliente lo escanea y ve el estado y detalle de su orden sin iniciar sesión, en `/seguimiento/<token>/` con enlace firmado), **correo automático** al cliente con el comprobante adjunto cuando la orden pasa a *Finalizada*, y **exportación de reportes a PDF y Excel**. |

### Reglas de negocio (RF04)

1. Un vehículo **no puede tener dos órdenes activas** (pendiente o en proceso) al mismo tiempo.
2. **Control de stock**: no se pueden usar más repuestos de los disponibles. El stock se descuenta al agregar un repuesto a la orden y se devuelve al quitarlo o al **cancelar** la orden.
3. **Flujo de estados por rol**: el mecánico asignado inicia y finaliza el trabajo; la recepción entrega o cancela. No se puede saltar estados ni retroceder.
4. Una orden **no puede finalizarse** sin mecánico asignado, sin diagnóstico y sin al menos un servicio realizado.
5. Las órdenes finalizadas, entregadas o canceladas **no se pueden modificar**, y solo se eliminan órdenes pendientes o canceladas.
6. El kilometraje de ingreso **no puede ser menor** al último kilometraje registrado del vehículo.
7. No se eliminan clientes con vehículos, vehículos con órdenes, ni servicios o repuestos ya usados (`on_delete=PROTECT`).

### Permisos por rol

| Función | Administrador | Recepcionista | Mecánico |
|---|:-:|:-:|:-:|
| Dashboard | ✔ general | ✔ general | ✔ solo sus órdenes |
| Clientes (crear, editar) | ✔ | ✔ | ✖ |
| Eliminar clientes o vehículos | ✔ | ✖ | ✖ |
| Vehículos (ver) | ✔ | ✔ | ✔ |
| Servicios y repuestos (crear, editar, eliminar) | ✔ | ✖ (solo ver) | ✖ (solo ver) |
| Crear y editar órdenes, asignar mecánico | ✔ | ✔ | ✖ |
| Ver órdenes | ✔ todas | ✔ todas | ✔ solo asignadas |
| Diagnóstico, servicios y repuestos de la orden | ✔ | ✔ | ✔ (sus órdenes) |
| Pasar a *En proceso* o *Finalizada* | ✔ | ✖ | ✔ (sus órdenes) |
| Pasar a *Entregada* o *Cancelada* | ✔ | ✔ | ✖ |
| Reportes y exportación | ✔ | ✔ | ✖ |
| Historial | ✔ todo | ✔ propio | ✔ propio |
| Gestión de usuarios y roles | ✔ | ✖ | ✖ |
| API: GET / POST | ✔ / ✔ | ✔ / ✔ (sin repuestos) | ✔ / ✖ |
| Crear o desactivar el acceso de un cliente | ✔ | ✔ | ✖ |

El rol **Cliente** solo tiene acceso a *Mis órdenes*, al detalle y comprobante PDF de sus propias órdenes y a su perfil. Cualquier otra página le responde 403, y una orden de otro cliente le responde 404.

---

## 2. Estructura del proyecto

```
tallermecanico/
├── manage.py
├── requirements.txt
├── .env.example
├── tallermecanico/          # configuración del proyecto
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
└── app/                     # aplicación del sistema
    ├── migrations/
    ├── templates/
    │   ├── 403.html, 404.html, 500.html
    │   └── app/             # base.html, login.html, inicio.html, clientes.html,
    │                        # form_cliente.html, vehiculos.html, form_vehiculo.html,
    │                        # servicios.html, form_servicio.html, repuestos.html,
    │                        # form_repuesto.html, ordenes.html, form_orden.html,
    │                        # orden_detalle.html, reportes.html, historial.html,
    │                        # perfil.html, usuarios.html, confirmar_eliminar.html ...
    ├── static/app/css/estilos.css
    ├── templatetags/taller_extras.py   # filtros: formato $ CLP, colores de estado
    ├── management/commands/            # crear_roles, cargar_demo
    ├── admin.py
    ├── apps.py
    ├── models.py            # modelos y flujo de estados
    ├── forms.py             # formularios con validaciones
    ├── views.py             # todas las vistas web
    ├── urls.py              # todas las rutas (web y API)
    ├── roles.py             # roles, decorador rol_requerido y RolRequeridoMixin
    ├── logica.py            # reglas de negocio, historial y consultas
    ├── validators.py        # RUT, patente y teléfono
    ├── documentos.py        # PDF, Excel, CSV y correo automático
    ├── serializers.py       # serializadores DRF
    ├── api.py               # vistas de la API REST
    ├── signals.py           # perfil automático e historial de sesiones
    └── tests.py
```

## 3. Modelo de datos

```
Cliente (1) ──< (N) Vehiculo (1) ──< (N) OrdenTrabajo >── (1) Usuario [mecánico]
                                              │
                         ┌────────────────────┴───────────────────┐
                 DetalleServicio >── Servicio          DetalleRepuesto >── Repuesto
Historial >── Usuario         Perfil ── (1:1) Usuario         Usuario >──< Group [rol]
```

---

## 4. Instalación local

Requisitos: **Python 3.10 o superior** (en clases usan 3.11, sirve).

```bash
# 1. Crear y activar el entorno virtual
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux / macOS

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. (Opcional) configuración: copiar .env.example como .env
copy .env.example .env         # Windows  (cp en Linux/macOS)

# 4. Crear las tablas
python manage.py makemigrations app
python manage.py migrate

# 5. Crear roles, usuarios de prueba y datos de ejemplo
python manage.py cargar_demo

# 6. Ejecutar
python manage.py runserver

# (Opcional) pruebas de validaciones
python manage.py test
```

Luego abrir http://127.0.0.1:8000. Para regenerar los datos de ejemplo usar `python manage.py cargar_demo --reset`. Sin datos de ejemplo, basta con `python manage.py crear_roles` y `python manage.py createsuperuser`.

> En desarrollo los correos del RF15 **se imprimen en la consola** donde corre `runserver`. Para enviarlos de verdad, configure SMTP en `.env` (ver `.env.example`).

## 5. Usuarios de prueba

| Rol | Usuario | Contraseña |
|---|---|---|
| Administrador | `admin` | `Admin.2026` |
| Recepcionista | `recepcion` | `Recepcion.2026` |
| Mecánico | `mecanico1` | `Mecanico.2026` |
| Mecánico | `mecanico2` | `Mecanico.2026` |
| Cliente | `cliente` | `Cliente.2026` |

Las cuentas de cliente creadas desde la ficha del cliente usan su **RUT** como usuario (se puede escribir con o sin puntos).

`cargar_demo` también crea 12 clientes, 15 vehículos, 8 servicios, 12 repuestos (algunos con stock bajo) y unas 38 órdenes repartidas en los últimos 6 meses, en todos los estados y con su historial.

---

## 6. API RESTful (Django REST Framework)

La API usa la misma base de datos que el sistema web, así que lo que se registra por la API aparece de inmediato en las páginas. Requiere autenticación:

- **Navegador**: inicie sesión en el sistema y abra `/api/` (interfaz navegable de DRF, con formulario para POST).
- **Postman / Insomnia**: pestaña *Authorization* → *Basic Auth* con un usuario de prueba.

| Método | Endpoint | Descripción | Roles |
|---|---|---|---|
| GET | `/api/` | Índice de endpoints | Todos |
| GET | `/api/clientes/` | Lista clientes. Filtro `?buscar=texto` | Todos |
| POST | `/api/clientes/` | Registra un cliente | Admin, Recepción |
| GET | `/api/clientes/<id>/` | Detalle de un cliente | Todos |
| GET | `/api/vehiculos/` | Lista vehículos. Filtros `?cliente=<id>`, `?buscar=` | Todos |
| POST | `/api/vehiculos/` | Registra un vehículo | Admin, Recepción |
| GET | `/api/vehiculos/<id>/` | Detalle de un vehículo | Todos |
| GET | `/api/repuestos/` | Lista repuestos. Filtro `?stock_bajo=1` | Todos |
| POST | `/api/repuestos/` | Registra un repuesto | Admin |
| GET | `/api/ordenes/` | Lista órdenes (el mecánico ve solo las suyas). Filtro `?estado=PENDIENTE` | Todos |
| GET | `/api/ordenes/<id>/` | Detalle de una orden con total | Todos |

Los POST aplican las mismas validaciones que la web (RUT, patente, duplicados) y quedan registrados en el historial como *"(vía API)"*.

**Ejemplo – registrar un cliente**

```http
POST /api/clientes/
Content-Type: application/json

{
  "nombre": "María José Fuentes",
  "rut": "11.111.111-1",
  "telefono": "+56912345678",
  "email": "maria@correo.cl",
  "direccion": "Av. España 450, Curicó"
}
```

Respuesta `201 Created`:

```json
{
  "id": 13,
  "nombre": "María José Fuentes",
  "rut": "11111111-1",
  "telefono": "+56912345678",
  "email": "maria@correo.cl",
  "direccion": "Av. España 450, Curicó",
  "creado": "2026-12-01T10:15:00-03:00",
  "cantidad_vehiculos": 0
}
```

Con un RUT inválido o repetido se responde `400 Bad Request`, por ejemplo `{"rut": ["Ya existe un cliente con este RUT."]}`. Sin autenticación se responde `403`.

**Ejemplo – registrar un vehículo**

```json
POST /api/vehiculos/
{ "patente": "KLRT45", "marca": "Kia", "modelo": "Morning", "anio": 2021,
  "color": "Rojo", "kilometraje": 35000, "cliente": 13 }
```

---

## 7. Despliegue en PythonAnywhere (gratuito)

1. Cree una cuenta *Beginner* en https://www.pythonanywhere.com. Su sitio quedará en `https://SUUSUARIO.pythonanywhere.com`.
2. Suba el proyecto a GitHub. En PythonAnywhere abra **Consoles → Bash** y ejecute:
   ```bash
   git clone https://github.com/SUUSUARIO/tallermecanico.git
   cd tallermecanico
   mkvirtualenv --python=/usr/bin/python3.12 taller-venv
   pip install -r requirements.txt
   ```
3. Cree el archivo `.env` (con `nano .env`):
   ```
   DJANGO_SECRET_KEY=<pegar aquí una clave larga>
   DJANGO_DEBUG=False
   DJANGO_ALLOWED_HOSTS=SUUSUARIO.pythonanywhere.com
   DJANGO_CSRF_TRUSTED_ORIGINS=https://SUUSUARIO.pythonanywhere.com
   SITIO_URL=https://SUUSUARIO.pythonanywhere.com
   ```
   Para generar la clave: `python -c "import secrets; print(secrets.token_urlsafe(50))"`
4. Prepare la base de datos y los archivos estáticos:
   ```bash
   python manage.py makemigrations app
   python manage.py migrate
   python manage.py cargar_demo
   python manage.py collectstatic --noinput
   ```
5. En la pestaña **Web** → *Add a new web app* → *Manual configuration* → *Python 3.12*. Luego configure:
   - **Source code** y **Working directory**: `/home/SUUSUARIO/tallermecanico`
   - **Virtualenv**: `/home/SUUSUARIO/.virtualenvs/taller-venv`
   - **Static files**: URL `/static/` → Directory `/home/SUUSUARIO/tallermecanico/staticfiles`
   - Active **Force HTTPS**.
6. Abra el **WSGI configuration file** (enlace en la misma pestaña), borre su contenido y deje:
   ```python
   import os
   import sys

   ruta = "/home/SUUSUARIO/tallermecanico"
   if ruta not in sys.path:
       sys.path.insert(0, ruta)

   os.environ["DJANGO_SETTINGS_MODULE"] = "tallermecanico.settings"

   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```
7. Presione **Reload** y entre a `https://SUUSUARIO.pythonanywhere.com`. Si algo falla, revise el **Error log** de la pestaña Web.

**Correo en el hosting**: las cuentas gratuitas de PythonAnywhere solo permiten SMTP hacia Gmail. Use una cuenta Gmail con *contraseña de aplicación* y agregue al `.env`:
```
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST_USER=sucorreo@gmail.com
EMAIL_HOST_PASSWORD=<contraseña de aplicación>
DEFAULT_FROM_EMAIL=Taller Mecánico <sucorreo@gmail.com>
```

**Actualizar el sitio después de cambios**: `git pull`, luego `python manage.py migrate` y `collectstatic` si corresponde, y **Reload**.

---

## 8. Guion sugerido para la demostración

1. Entrar como **recepcion** → panel → crear un cliente con un RUT inválido (muestra el error) y luego con uno válido → agregarle un vehículo.
2. Crear una orden para ese vehículo y asignar a *Jorge Rojas*. Intentar crear otra orden para el mismo vehículo para mostrar la regla 1.
3. Entrar como **mecanico1** → ver solo sus órdenes → *En proceso* → diagnóstico → agregar servicio y repuesto. Pedir más stock del disponible para mostrar la regla 2 → *Finalizada* (el correo aparece en la consola o llega al cliente).
4. Como mecánico, escribir `/clientes/` o `/reportes/` en la barra de direcciones → **403**.
5. Volver como **recepcion** → *Entregada* → *Reportes* → filtrar y exportar a PDF, Excel y CSV.
6. Como **admin**: historial completo, gestión de usuarios (cambiar un rol) y API en `/api/` (GET y POST, luego ver el registro en la web).

---

## 9. Declaración de uso de inteligencia artificial

>
>
> Para este proyecto utilicé Claude (Anthropic) como asistente de programación. Me sirvió para generar la estructura inicial del proyecto Django, los modelos, las vistas y las plantillas, y para redactar este README. Revisé, ejecuté y probé el código en mi equipo, ajusté lo necesario y realicé el despliegue en el hosting. Además, adapté la organización del proyecto a la estructura trabajada en clases y utilicé la herramienta para resolver los errores que surgieron durante la instalación y el despliegue. El uso de IA fue un apoyo en el desarrollo; la revisión, las pruebas y las decisiones finales sobre el sistema fueron mías.
