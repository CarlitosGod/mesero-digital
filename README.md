# Mesero Digital

Aplicación para restaurantes donde el cliente pide desde su celular. Cada mesa tiene un código QR; al escanearlo se abre la carta, el cliente arma su pedido y lo manda directo a la cocina. También puede llamar al mesero o pedir la cuenta con un botón. La cocina ve los pedidos en un tablero y el personal de salón ve qué mesas están ocupadas, cuánto llevan y quién está llamando.

Backend en Django + Django REST Framework, frontend en Angular 22.

![Vista del cliente](docs/cliente.png)
![Tablero de cocina](docs/cocina.png)
![Salón y caja](docs/salon.png)

## Cómo funciona

1. El cliente escanea el QR de la mesa y entra a `/mesa/<token>`. No necesita cuenta ni instalar nada.
2. Agrega platos al carrito, escribe cambios si quiere ("sin cebolla") y envía el pedido.
3. El pedido aparece en la pantalla de la cocina (`/cocina`) en la columna Nuevos. La cocina lo mueve a En preparación, luego a Listo y por último a Entregado.
4. El cliente ve el estado de cada pedido en la pestaña Mi cuenta, que se actualiza sola cada 10 segundos.
5. Si el cliente toca "Llamar mesero" o "Pedir cuenta", el aviso sale en la pantalla de salón (`/salon`).
6. Desde salón se cobra la mesa, lo que marca sus pedidos como pagados y la deja libre.

La carta, las mesas y los precios se manejan desde el admin de Django (`/admin`).

## Estructura

```
backend/                 Django
  config/                settings y urls del proyecto
  restaurante/
    models.py            Mesa, Categoria, Plato, Pedido, ItemPedido, Llamado
    serializers.py
    views.py             endpoints del cliente y del personal
    tests.py
    management/commands/cargar_demo.py

frontend/                Angular
  src/app/
    core/                servicios, modelos, interceptor, guard
    pages/
      mesa/              vista del cliente
      cocina/            tablero de la cocina
      salon/             mesas, llamados, cobro y QR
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
python manage.py cargar_demo   # crea 8 mesas, la carta y el usuario admin / admin123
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

Abre http://localhost:4200, entra con `admin` / `admin123` y desde Salón puedes ver el QR de cada mesa y abrir la vista del cliente.

### Pruebas del backend

```bash
cd backend
python manage.py test
```

## API

| Método | Ruta | Quién | Para qué |
|---|---|---|---|
| GET | `/api/menu/` | cliente | carta con los platos disponibles |
| GET | `/api/mesas/<token>/` | cliente | datos de la mesa |
| GET | `/api/mesas/<token>/pedidos/` | cliente | cuenta abierta de la mesa |
| POST | `/api/mesas/<token>/pedidos/` | cliente | crear pedido |
| POST | `/api/mesas/<token>/llamar/` | cliente | llamar mesero o pedir cuenta (`{"tipo": "mesero" \| "cuenta"}`) |
| GET | `/api/mesas/<token>/qr.svg` | cualquiera | imagen QR de la mesa |
| POST | `/api/auth/login/` | personal | devuelve el token |
| GET | `/api/staff/pedidos/?activos=1` | personal | pedidos que la cocina debe mover |
| POST | `/api/staff/pedidos/<id>/avanzar/` | personal | pasa el pedido al siguiente estado |
| POST | `/api/staff/pedidos/<id>/cancelar/` | personal | cancela el pedido |
| GET | `/api/staff/llamados/` | personal | llamados sin atender |
| POST | `/api/staff/llamados/<id>/atender/` | personal | marca el llamado como atendido |
| GET | `/api/staff/mesas/` | personal | resumen de cada mesa |
| POST | `/api/staff/mesas/<id>/cerrar/` | personal | cobra la mesa |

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
| `FRONTEND_URL` | `http://localhost:4200` (se usa en el QR y en CORS) |

## Ideas para seguir

- Cambiar las consultas periódicas por WebSockets con Django Channels.
- Fotos de los platos (el modelo ya tiene `imagen_url`).
- Dividir la cuenta entre varias personas.
- Pago en línea.
- Reportes de ventas por día y por plato.
