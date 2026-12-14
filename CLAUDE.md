# Manzanitas: tienda online

Tienda online para un emprendimiento de marroquinería y costura creativa. La dueña (no técnica) administra todo desde el panel de Django. Respondé en español rioplatense.

## Stack
- Python 3.13, Django 6.1 (actualizar a 6.2 LTS cuando salga, abril 2027).
- Panel de administración: django-unfold.
- Tienda: plantillas de Django + HTMX (django-htmx) + Alpine.js + Tailwind. Para respuestas HTMX usar template partials de Django 6.
- Base de datos: PostgreSQL 17. Desarrollo: servicio `db` del docker-compose. Producción: Neon. La conexión siempre sale de `DATABASE_URL` (dj-database-url con `conn_health_checks=True`, porque Neon se apaga tras 5 min sin uso).
- Estáticos con WhiteNoise.
- Fotos de productos (media): en producción van a Cloudflare R2 con django-storages (backend S3); en desarrollo se guardan en disco local (`media/`). El backend se elige por variables de entorno: si está definida `R2_BUCKET` se usa R2; si no, disco local.
- Solo las fotos de productos van en el bucket público. Los comprobantes de pago van en un bucket privado y se ven con URL firmada.
- Fotos optimizadas: al subirlas se guarda una versión de máximo 1600 px de lado en WebP, para no servir fotos de celular de varios MB. Se implementa cuando armemos los modelos del catálogo.

## Cómo se trabaja
- Todo corre en Docker. Levantar: `docker compose up`. Comandos de Django: `docker compose run --rm web python manage.py <comando>`.
- No instalar paquetes en el sistema: agregarlos a `requirements.txt` y reconstruir con `docker compose build`.
- Los secretos van solo en `.env` (nunca al repo ni a la imagen). `.env.example` documenta las variables.
- Portabilidad: en producción nada puede depender del disco local ni de tareas programadas (cron), y toda la configuración sale de variables de entorno.
- Las decisiones de arquitectura están en docs/decisiones/. Si una tarea contradice un ADR, avisame antes de seguir.

## Flujo de trabajo
- Al empezar una sesión: correr `gh issue list` y proponer el próximo issue del milestone abierto.
- Claude Code puede crear issues (mostrando antes el texto), crear la rama y escribir el código.
- Claude Code NO hace commits, push ni PR. Trabaja un ítem de la checklist por vez, frena, muestra qué archivos cambió y propone el mensaje de commit. Yo reviso con `git diff` y commiteo.
- Una rama por issue: `tipo/<número>-<descripcion-corta>` (feat, fix, docs, chore).
- Commits con Conventional Commits en español, ej. `feat(catalogo): agregar variantes`.
- Al terminar: Claude Code verifica los criterios de aceptación y redacta el comentario del issue y la descripción del PR con `Closes #<número>`. El push y el PR los hago yo.
- No crear ni cerrar issues sin mostrarme antes el texto.

## Producción (todavía no armada)
- Máquina virtual e2-micro de Google Cloud (plan gratis, región us-east1) + Neon (PostgreSQL) + Cloudflare R2 (fotos). Descartamos Vercel: su plan gratis no permite uso comercial y su límite de 4,5 MB por request complica subir fotos desde el panel.
- En la VM, Docker Compose: `web` (Gunicorn, 2 workers) + `caddy` (solo proxy HTTPS hacia Gunicorn; no sirve /media).
- 1 GB de RAM: swap activado y la imagen se construye en GitHub Actions, no en el servidor.
- Dominio registrado en DonWeb, con el DNS en Cloudflare (en DonWeb solo se cambian los nameservers). El registro A de la VM va en "DNS only" (nube gris) para que Caddy saque el certificado sin problemas.
- Las fotos se sirven desde un subdominio propio conectado al bucket de R2 (ej. `img.<dominio>`, variable `R2_PUBLIC_DOMAIN`). Nunca usar la URL r2.dev en producción: tiene límite de tráfico y es solo para pruebas.
- Alerta de presupuesto de USD 1 en GCP para enterarnos si algo se sale del plan gratis.

## Modelo del negocio
- Diseño del catálogo: ADR 0006. Categoría → producto (en el panel, "Modelo"; en el código, `Producto`) → variantes. Un modelo necesita al menos una variante activa para publicarse.
- Cada variante tiene color, material y tamaño obligatorios (únicos entre no eliminadas), precio, stock y días de fabricación. El modelo no tiene precio: la tienda muestra "desde $X".
- Colores (hex y segundo tono opcional) y materiales son catálogos que se desactivan si están en uso. Los tamaños son de cada modelo, con sus medidas; si tiene uno solo ("Único"), el panel se lo asigna a las variantes y la tienda oculta el selector.
- Stock: saldo en la variante y `MovimientoStock` (ingreso, venta, cancelación, ajuste) en la misma transacción; cada cambio manual en el panel es un "ajuste". Con stock 0 se puede pedir igual: "Se hace a pedido" con los días hábiles de la variante.
- Bordado por variante: `acepta_bordado`, `precio_bordado` y `max_letras_bordado`, los decide la dueña.
- Fotos por modelo y color. Un modelo se publica solo con al menos una variante activa y 2 fotos de cada color de sus variantes activas ("Faltan fotos" en el panel).
- Los ítems de un pedido guardan una copia del nombre, la variante y el precio del momento de la compra, el texto y el precio del bordado, y, si se vendió a pedido, los días de fabricación prometidos.
- Formas de pago:
  - Transferencia (principal, sin comisión): el pedido queda "pendiente de pago", el cliente manda el comprobante por WhatsApp o lo sube, la dueña lo confirma en el panel. Los pedidos sin pagar vencen a las 48 h, sin tareas programadas: el pedido guarda `vence_el` y uno pendiente de pago con `vence_el` en el pasado se considera vencido al consultarlo (método del modelo o del manager). Sin cron.
  - Efectivo (al retirar o al recibir).
  - Mercado Pago Checkout Pro: programado pero apagado con una opción de configuración. Un pago se da por aprobado solo cuando llega el webhook, nunca por la URL de retorno.
- La tabla de pagos está separada de la de pedidos: monto, comprobante, quién lo confirmó y cuándo, y `mp_payment_id` único cuando corresponde.
- Entrega: retiro en el taller (sin cargo) o envío a domicilio (costo a coordinar por WhatsApp).
- Aviso del pedido: link de WhatsApp (wa.me) con el resumen armado + pedido visible en el panel.
- Fase 2 (no implementar todavía, pero no bloquearla): materias primas con unidad y stock, receta de consumo por variante y movimientos de materia prima.
- Devoluciones: solo los ítems con bordado no tienen derecho de arrepentimiento (art. 1116, inc. a, CCyC; avisarlo en el checkout). Todo lo demás sí, aunque se haya fabricado después de la compra: 10 días y botón de arrepentimiento visible en el inicio.
- Plata en `DecimalField(max_digits=12, decimal_places=2)`, cantidades de materia prima en `DecimalField(max_digits=10, decimal_places=3)`, estados con `TextChoices`, borrado lógico en el catálogo.

## Diseño
- Prototipo aprobado por la clienta: `docs/prototipo.html` (abrirlo en el navegador). Es la referencia de pantallas, textos y comportamiento.
- Celular primero. Colores: fondo #FFF5F8, texto #2B1A20, botones #D6286A, precios y links #C91E5E, puntada #EE3875, rosa claro #FCE4EC, texto secundario #6E5560.
- Tipografías: Dancing Script (títulos de marca) y Nunito (todo lo demás). Detalle de marca: bordes punteados tipo costura.
