# ADR 0006: Diseño del catálogo
- Estado: Aceptada
- Fecha: 2026-12-12

## Contexto
Acordado con la clienta entre el 2026-12-07 y el 2026-12-12. Los modelos (de una sola categoría) varían por color, material y tamaño; algunos tienen varios tamaños, cada uno con sus medidas. Hay colores de dos tonos, materiales combinados y una foto por color. Si no hay stock de una variante, se fabrica a pedido con una demora en días hábiles propia. El bordado de nombre se ofrece solo en algunas variantes. El forro y el cierre van en la descripción.

## Decisión
- **Categoria** (sin imagen ni descripción) → **Producto** (en el panel, "Modelo"), sin precio.
- **Tamano** de cada modelo, con sus medidas; "Único" si tiene uno solo. **Color** (hex y segundo tono opcional) y **Material** (una combinación es una entrada propia) son catálogos que se desactivan en lugar de borrarse si están en uso.
- **Variante** con color, material y tamaño obligatorios (el tamaño, del mismo modelo), únicos entre no eliminadas; precio, stock (unidades listas, >= 0), días de fabricación (> 0) y bordado: `acepta_bordado`, `precio_bordado` y `max_letras_bordado`, obligatorios solo si acepta. Si el modelo tiene un solo tamaño, el panel se lo asigna solo.
- **MovimientoStock** (ingreso, venta, cancelación, ajuste): saldo en la variante y movimiento en la misma transacción. Cada cambio manual en el panel es un "ajuste".
- **Imagen** por modelo y color.
- Un modelo se guarda siempre, pero se publica solo con al menos una variante activa y 2 fotos de cada color de sus variantes activas.
- Tienda: "desde $X" con la variante activa más barata; "Listo para entregar" con stock, "Se hace a pedido" con los días hábiles si no hay.
- Arrepentimiento: no aplica solo a los ítems con bordado (art. 1116, inc. a, CCyC).

## Alternativas descartadas
- **Opciones genéricas (Atributo, ValorAtributo, VarianteValor):** formularios dinámicos, clave de combinación y alta en dos pasos para tres opciones conocidas. Implementado en el #5 y el #6.
- **Color y material con FK hacia la variante:** repiten cada color en cada variante y no permiten filtrar por color.
- **Un producto por color.**
- **Tamaños compartidos entre modelos:** las medidas dependen de cada modelo.
- **Medidas o fotos por variante:** se repetirían en cada color, material o tamaño.
- **Varios colores por variante con tabla intermedia:** la base no puede impedir combinaciones repetidas.
- **Precio base en el modelo y precio opcional en la variante:** el mismo dato en dos lugares.
- **Tabla de características:** lo que no está cubierto va en la descripción.
- **Tabla de personalizaciones:** hay un solo tipo, el bordado.
- **Bordado en el modelo o en la configuración de la tienda:** la dueña decide por variante si acepta bordado, cuánto cuesta y cuántas letras entran.
- **Tabla "stock" aparte de la variante:** uno a uno, equivale a una columna. Lo que va aparte es el historial.
- **`hecho_a_pedido` en el modelo:** mezclaba disponibilidad (stock y días) con la excepción legal (bordado).
- **"Modelo" como nombre de la clase:** se confunde con los modelos de Django.

## Consecuencias
- Se rehacen los modelos y la migración inicial; hay que reiniciar la base de desarrollo en las dos notebooks.
- El panel queda más simple: cada variante son tres selectores más precio, stock, días y bordado.
- Las combinaciones crecen rápido: issue #15 para generarlas.
- La fecha estimada de entrega necesita una fuente de feriados, a definir.
