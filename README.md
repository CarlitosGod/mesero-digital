# Mesero Digital

Aplicación para restaurantes donde el cliente pide desde su celular. Cada mesa tiene un código QR; al escanearlo se abre la carta, el cliente arma su pedido y lo manda directo a la cocina. También puede llamar al mesero o pedir la cuenta con un botón. La cocina ve los pedidos en un tablero y el personal de salón ve qué mesas están ocupadas, cuánto llevan y quién está llamando.

Backend en Django + Django REST Framework, frontend en Angular 22.

![Vista del cliente](docs/cliente.png)
![Tablero de cocina](docs/cocina.png)
![Salón y caja](docs/salon.png)

## Demo en vivo

**https://cjurbano2001.pythonanywhere.com**

- Vista del cliente: entra a Salón, abre el QR de cualquier mesa y pide desde ahí (o escanéalo con el celular).
- Cocina, salón y gestión: entra con el usuario **`demo`** y la clave **`demo1234`**. Es personal del restaurante, no administrador: en Gestión ve la carta, las mesas y las estadísticas en solo lectura.
- Es un demo compartido: lo que pidas lo ven los demás visitantes. Se limpia de vez en cuando con `python manage.py reiniciar_demo`.
- Las estadísticas muestran un historial de pedidos de ejemplo de los últimos 60 días, creado con `python manage.py generar_historial_demo`.

Corre en el plan gratis de [PythonAnywhere](https://www.pythonanywhere.com/): Django entrega la API y el frontend de Angular ya compilado desde la misma dirección.

### Cómo actualizar el despliegue

Node no existe en PythonAnywhere, así que Angular se compila en el PC y se sube con `scripts/desplegar_pythonanywhere.py`. El script usa la API de PythonAnywhere y lee tres variables de entorno: `PA_USERNAME`, `PA_HOST` (`www.pythonanywhere.com`) y `PA_API_TOKEN` (Account > API Token).

Si cambió el backend, primero en una consola Bash de PythonAnywhere:

```bash
cd ~/mesero-digital && git pull
cd backend && source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
```

Después, en el PC, desde la raíz del repositorio:

```bash
python scripts/desplegar_pythonanywhere.py                 # compila, sube, revisa la configuración y recarga
python scripts/desplegar_pythonanywhere.py --solo-frontend # si solo cambió Angular
```

Lo que hace el script:

1. Compila Angular con `npm run build`.
2. Sube `frontend/dist/frontend/browser` y borra en el servidor los bundles viejos.
3. Sin `--solo-frontend`: crea la web app si no existe (Python 3.13, configuración manual) y le pone el virtualenv, la carpeta del código, el mapeo `/static/`, HTTPS forzado y el archivo WSGI.
4. Recarga la web app.

La primera vez, antes del script, hay que preparar el servidor desde una consola Bash de PythonAnywhere:

```bash
git clone https://github.com/CarlitosGod/mesero-digital.git ~/mesero-digital
cd ~/mesero-digital/backend
python3.13 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
DOMINIO="$(whoami | tr '[:upper:]' '[:lower:]').pythonanywhere.com"
cat > .env <<FIN
DJANGO_SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(50))")
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=$DOMINIO
DJANGO_CSRF_TRUSTED_ORIGINS=https://$DOMINIO
DJANGO_HTTPS=1
DEMO_PASSWORD=demo1234
FIN
chmod 600 .env
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
python manage.py cargar_demo
python manage.py crear_gerente
python manage.py generar_historial_demo
```

`crear_gerente` muestra una sola vez la clave del administrador de Gestión: guárdala en ese momento.

## Cómo funciona

1. El cliente escanea el QR de la mesa y entra a `/mesa/<token>`. No necesita cuenta ni instalar nada.
2. Agrega platos al carrito, escribe cambios si quiere ("sin cebolla") y envía el pedido.
3. El pedido aparece en la pantalla de la cocina (`/cocina`) en la columna Nuevos. La cocina lo mueve a En preparación, luego a Listo y por último a Entregado.
4. El cliente ve el estado de cada pedido en la pestaña Mi cuenta, que se actualiza sola cada 10 segundos.
5. Si el cliente toca "Llamar mesero" o "Pedir cuenta", el aviso sale en la pantalla de salón (`/salon`).
6. Desde salón se cobra la mesa, lo que marca sus pedidos como pagados y la deja libre.
7. En Gestión (`/gestion`) el administrador maneja la carta, las categorías y las mesas, y ve las estadísticas de ventas.

## Gestión y permisos

Hay dos niveles de personal:

- **Administrador**: un superusuario o un miembro del grupo `Administradores` (lo crea una migración). En Gestión puede crear, editar y borrar.
- **Personal normal** (`is_staff`, como `demo`): cocina y salón, y Gestión en solo lectura. Los botones de cambios no aparecen y la API responde 403.

Gestión tiene tres pestañas:

- **Carta**: platos por categoría con un interruptor de disponible, formulario para crear o editar platos y orden de las categorías. Un plato que ya se pidió no se puede borrar (los pedidos lo guardan); se marca como no disponible. Los cambios le llegan al cliente en la siguiente consulta, sin recargar.
- **Mesas**: crear, activar o desactivar, borrar y ver o imprimir el QR. Solo se borra una mesa que nunca tuvo pedidos; si ya tuvo, se desactiva.
- **Estadísticas**: ventas por día, pedidos por día de la semana y por hora, platos más pedidos, ticket promedio y cancelaciones, en 7, 30, 90 días o un rango propio. Cuentan solo pedidos no cancelados y agrupan las fechas en hora de Colombia.

Para tener un administrador sin darle el superusuario, `python manage.py crear_gerente` crea (o actualiza) el usuario `gerente` dentro del grupo `Administradores`. La clave sale de la variable `GERENTE_PASSWORD`; si no está, el comando genera una y la muestra una sola vez. Si el usuario ya existe no le cambia la clave, salvo con `--nueva-clave`.

El admin de Django (`/admin`) sigue disponible para el superusuario.

## Estructura

```
backend/                 Django
  config/                settings y urls del proyecto
  restaurante/
    models.py            Mesa, Categoria, Plato, Pedido, ItemPedido, Llamado
    serializers.py
    views.py             endpoints del cliente y del personal
    tests.py
    management/commands/
      cargar_demo.py     mesas, carta y usuario demo
      reiniciar_demo.py  borra los pedidos y llamados abiertos para limpiar el demo
      generar_historial_demo.py  pedidos de ejemplo de los últimos 60 días para las estadísticas
      crear_gerente.py   usuario administrador de Gestión

scripts/
  desplegar_pythonanywhere.py   compila Angular y despliega en PythonAnywhere

frontend/                Angular
  src/app/
    core/                servicios, modelos, interceptor, guard
    pages/
      mesa/              vista del cliente
      cocina/            tablero de la cocina
      salon/             mesas, llamados, cobro y QR
      gestion/           carta, mesas y estadísticas del administrador
      login/
      inicio/
```

## Correrlo en local

Necesitas Python 3.12 o superior y Node 22 o superior.

### Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # en Windows
# source venv/bin/activate     # en Linux o Mac
pip install -r requirements.txt
python manage.py migrate
python manage.py cargar_demo   # crea 8 mesas, la carta y el usuario de personal demo / demo1234
python manage.py runserver
```

`cargar_demo` imprime el link de cada mesa. Ese link es el mismo que va dentro del QR.

### Frontend

En otra terminal:

```bash
cd frontend
npm install
npm start
```

Abre http://localhost:4200, entra con `demo` / `demo1234` y desde Salón puedes ver el QR de cada mesa y abrir la vista del cliente.

### Pruebas del backend

```bash
cd backend
python manage.py test
```

## Desplegar en la red local (un PC con Windows como servidor)

Así los celulares de los clientes, la pantalla de la cocina y el equipo de caja entran por la IP del PC, sin internet.

Lo que hace `backend/iniciar_servidor.bat`:

1. Compila el frontend de Angular (`npm run build`).
2. Aplica las migraciones y junta los archivos estáticos del admin.
3. Arranca Django con [Waitress](https://docs.pylonsproject.org/projects/waitress/) en el puerto 8000, escuchando en toda la red.

Django entrega el frontend compilado y la API por el mismo puerto (con [WhiteNoise](https://whitenoise.readthedocs.io/)), así que basta una sola dirección, por ejemplo `http://192.168.1.20:8000`.

Pasos la primera vez, en el PC que va a hacer de servidor:

1. Instala las dependencias del backend y del frontend como en "Correrlo en local".
2. Abre el puerto 8000 en el firewall de Windows. En PowerShell como administrador:

   ```powershell
   netsh advfirewall firewall add rule name="Mesero Digital" dir=in action=allow protocol=TCP localport=8000 profile=private
   ```

   La red Wi-Fi o cableada tiene que estar como red privada (Configuración > Red e Internet > propiedades de la red).
3. Doble clic en `backend/iniciar_servidor.bat`. La ventana muestra la dirección que deben abrir los demás equipos.

Los QR de las mesas toman la dirección con la que abriste la página de Salón. Ábrela por la IP (no por `localhost`) antes de imprimirlos. Conviene reservar la IP del PC en el router para que no cambie y los QR sigan sirviendo.

## API

| Método | Ruta | Quién | Para qué |
|---|---|---|---|
| GET | `/api/menu/` | cliente | carta con los platos disponibles |
| GET | `/api/mesas/<token>/` | cliente | datos de la mesa |
| GET | `/api/mesas/<token>/pedidos/` | cliente | cuenta abierta de la mesa |
| POST | `/api/mesas/<token>/pedidos/` | cliente | crear pedido |
| POST | `/api/mesas/<token>/pedidos/<id>/cancelar/` | cliente | cancelar su pedido mientras siga en Recibido (`{"motivo": "..."}`) |
| POST | `/api/mesas/<token>/llamar/` | cliente | llamar mesero o pedir cuenta (`{"tipo": "mesero" \| "cuenta"}`) |
| GET | `/api/mesas/<token>/qr.svg` | cualquiera | imagen QR de la mesa |
| POST | `/api/auth/login/` | personal | devuelve el token |
| GET | `/api/staff/pedidos/?activos=1` | personal | pedidos que la cocina debe mover |
| GET | `/api/staff/pedidos/?cancelados_cliente=1` | personal | pedidos que cancelaron los clientes en los últimos 10 minutos |
| POST | `/api/staff/pedidos/<id>/avanzar/` | personal | pasa el pedido al siguiente estado |
| POST | `/api/staff/pedidos/<id>/cancelar/` | personal | cancela el pedido (no si ya está listo para servir) |
| GET | `/api/staff/llamados/` | personal | llamados sin atender |
| POST | `/api/staff/llamados/<id>/atender/` | personal | marca el llamado como atendido |
| GET | `/api/staff/mesas/` | personal | resumen de cada mesa |
| GET, POST | `/api/gestion/categorias/` | personal lee, administrador cambia | categorías (`PATCH` y `DELETE` en `<id>/`; solo se borra si no tiene platos) |
| GET, POST | `/api/gestion/platos/` | personal lee, administrador cambia | todos los platos (`PATCH` y `DELETE` en `<id>/`; no se borra si ya se pidió) |
| GET, POST | `/api/gestion/mesas/` | personal lee, administrador cambia | mesas (`PATCH` en `<id>/` para activar o desactivar; `DELETE` solo si nunca tuvo pedidos) |
| GET | `/api/gestion/estadisticas/?desde=&hasta=` | personal | estadísticas del rango (por defecto, los últimos 30 días) |
| POST | `/api/staff/mesas/<id>/cerrar/` | personal | cobra la mesa |

Las rutas de la cuenta del cliente (`pedidos/`, `pedidos/<id>/cancelar/` y `llamar/`) piden el encabezado `X-Cuenta` con el `cuenta_actual` que devuelve `/api/mesas/<token>/`. Ese código cambia cada vez que se cobra la mesa; con uno viejo responden `409 {"detail": "cuenta_cerrada"}` y no devuelven pedidos. Así el cliente anterior no ve lo que piden quienes se sientan después.

Las rutas del personal piden el encabezado `Authorization: Token <token>` y un usuario con `is_staff`.

## Qué se usa de Angular

Si estás leyendo el código para aprender, estos son los puntos donde se ve cada cosa:

- Componentes standalone y lazy loading de rutas: `app.routes.ts`
- Signals (`signal`, `computed`) para el estado: `core/carrito.service.ts`
- Parámetros de la URL como `input()`: `pages/mesa/mesa.ts` con `withComponentInputBinding()` en `app.config.ts`
- Control de flujo nuevo en plantillas (`@if`, `@for`, `@empty`): `pages/mesa/mesa.html`
- HttpClient e interceptor funcional para el token: `core/auth.interceptor.ts`
- Guard funcional para proteger rutas: `core/auth.guard.ts`
- RxJS para consultar cada X segundos (`timer`, `switchMap`, `forkJoin`, `takeUntilDestroyed`): `pages/cocina/cocina.ts` y `pages/salon/salon.ts`
- Formularios con `ngModel`: `pages/login/login.ts`
- Pipes `currency` y `date` con formato colombiano: `app.config.ts`

## Variables de entorno (backend)

| Variable | Por defecto |
|---|---|
| `DJANGO_SECRET_KEY` | una clave de desarrollo; cámbiala en producción |
| `DJANGO_DEBUG` | `1` |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | vacío; en internet, la dirección con https (para el admin) |
| `DJANGO_HTTPS` | apagado; con `1` las cookies del admin solo viajan por https |
| `FRONTEND_URL` | `http://localhost:4200` (se usa en el QR y en CORS) |
| `DEMO_PASSWORD` | `demo1234`; clave del usuario `demo` que crea `cargar_demo` |
| `GERENTE_PASSWORD` | sin valor; si no está, `crear_gerente` genera una clave y la muestra una vez |

También se pueden poner en `backend/.env` (una por línea, `NOMBRE=valor`). Ese archivo no se sube a GitHub, y las variables que ya estén definidas en el sistema tienen prioridad.

Para entrar al admin de Django (`/admin`) crea tu propio superusuario con `python manage.py createsuperuser`. La carta y las mesas también se manejan desde Gestión.

## Ideas para seguir

- Cambiar las consultas periódicas por WebSockets con Django Channels.
- Fotos de los platos (el modelo ya tiene `imagen_url`).
- Dividir la cuenta entre varias personas.
- Pago en línea.
- Reportes de ventas por día y por plato.
