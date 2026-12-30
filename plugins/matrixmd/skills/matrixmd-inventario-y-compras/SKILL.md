---
name: matrixmd-inventario-y-compras
description: Administra catálogo de productos e impuestos (IVA/INC), control de existencias (stock), paquetes y composición BOM de tratamientos, proveedores (CC/NIT), órdenes de compra/pedido (entradas y salidas de inventario) y reportes de inventario/kardex en MatrixMD. Úsalo para crear o actualizar productos, ajustar existencias, armar BOM de tratamientos, registrar proveedores, cerrar o reabrir órdenes de compra y auditar movimientos de stock. Use for clinic products, taxes, stock management, treatment packages/BOM, suppliers/providers, purchase orders, and stock/kardex reports. No lo uses para ventas o facturación a pacientes (usa matrixmd-ventas-y-facturacion) ni para asignar tratamientos a un paciente específico (usa matrixmd-pacientes).
---

# Inventario, Productos, Tratamientos y Compras en MatrixMD

Guía operativa para gestionar catálogo de productos, existencias (`ManageStock` / `StockUnits`), composición de paquetes de tratamientos, proveedores y órdenes de compra en clínicas MatrixMD.

## Conexión MCP y arranque

- **Conector MCP incluido**: este plugin incluye el conector autenticado `matrixmd` preconfigurado para clínicas MatrixMD (sesión iniciada con la cuenta del usuario y alcance `mcp.tenant`).
- **Servidor sin estado**: toda herramienta de clínica exige `tenantslug` como primer argumento (obtenido de `tenant_list`). Cuota por tenant: 200 solicitudes/min y 2.000 solicitudes/día (`America/Bogota`).
- **Secuencia de arranque**:
  1. Llama `tenant_list` (y `whoami` si necesitas confirmar cuenta o alcances). Confirma la clínica si el usuario tiene más de una.
  2. Llama `permissions_list(tenantslug)` al iniciar flujos de inventario/compras o ante el primer `permission_denied`: recuerda que el rol `4 Asistente` suele tener acceso a productos y existencias pero **no** a proveedores, órdenes de compra ni reportes de stock.

## Flujo de negocio real

### 1. Catálogo de productos e impuestos (`product_read`, `product_write`, `clinic_list_read`)

1. **Consultar impuestos activos antes de fijar precios**:
   - Llama `clinic_list_read(list="taxes", taxGroupId=1)` para **IVA** y `taxGroupId=2` para **INC**. Nunca inventes `ivaTaxId`/`incTaxId` (un ID inexistente o del grupo equivocado devuelve `unknown_tax`).
2. **Crear o actualizar productos (`product_write`)**:
   - Crear (sin `productId`): exige `productName` y **`cost` (precio con impuestos) o `baseCost` (base gravable)** — el otro se deriva automáticamente con `Cost / (1 + IVA% + INC%)`. Si envías ambos y no coinciden con el factor tributario, el backend rechaza con `inconsistent_prices`.
   - Actualizar (con `productId`): al cambiar un impuesto, MatrixMD conserva `Cost` y recalcula `BaseCost`. Pasar `ivaTaxId: null` o `incTaxId: null` elimina la relación de impuesto correspondiente.
   - Archivar (`productId` + `status="archived"` + `confirm: true`): desactiva (`Active=0`) **sin reactivación**.
   - **Invariante clave**: `product_write` **no modifica existencias** ni arma compras ni BOM de tratamientos; usa `stock_write`, `purchase_order_write` o `treatment_write`.

### 2. Existencias de productos (`stock_read`, `stock_write`)

1. Consulta niveles y alertas (`ManageStock`, `StockUnits`, `StockUnitsAlert`) con `stock_read` (o `product_read`).
2. Actualiza existencias con `stock_write(productId, manageStock?, stockUnits?)`:
   - **Invariante estricto**: cuando `ManageStock` es `false`, la grilla de Existencias deshabilita el campo y **`stock_write` rechaza cualquier envío de `stockUnits`**; primero habilita `manageStock: true` (en la misma llamada o antes). Tampoco se aceptan valores negativos.
   - `stock_write` no crea ni archiva productos.

### 3. Paquetes de tratamientos y composición BOM (`treatment_read`, `treatment_write`)

1. **Creación en dos pasos obligatorios**:
   - **Paso 1 (encabezado)**: llama `treatment_write` sin `treatmentId` enviando `treatmentDescription`, `cost` o `baseCost` (misma derivación de IVA/INC), `scheduledAppointments` (def `0`), `comments?`, `ivaTaxId?`, `incTaxId?`. **No se permite enviar `medicines` ni `products` en la creación**.
   - **Paso 2 (composición BOM)**: actualiza con `treatmentId` enviando `medicines[]` (`medicineId`, `quantity`) y/o `products[]` (`productId`, `productCost?`, `quantity?` def `1`) o removiendo filas (`removeMedicineIds`, `removeProductIds`).
2. **Invariantes de BOM**:
   - Duplicar un medicamento o producto activo en el mismo tratamiento devuelve error.
   - Al vender un paquete en una orden de venta cerrada/facturada, el stock se descuenta según `Treatments_Products` (`TreatmentProductQuantity × SaleOrderItems.Quantity`).
   - Archivar (`status="archived"`, `confirm: true`) es irreversible (sin reactivación). `treatment_write` no asigna tratamientos a pacientes ni ejecuta sesiones clínicas.

### 4. Proveedores (`provider_read`, `provider_write`)

1. Busca siempre antes de crear (`provider_read(query=...)`, mínimo 2 caracteres por identificación o nombre).
2. **Regla estricta de identificación colombiana**: `provider_write` solo acepta **`identificationTypeId = 1` (CC)** o **`identificationTypeId = 13` (NIT)**; cualquier otro ID es rechazado. `identification` y `fullName` son obligatorios y las órdenes de compra rechazan proveedores con `Identification` vacía.
3. Archivar (`status="archived"`, `confirm: true`) desactiva (`Active=0`) sin reactivación.

### 5. Órdenes de compra y pedido (`purchase_order_read`, `purchase_order_write`)

1. **Catálogos previos**: `purchase_order_read(catalog="negotiationTypes")` (`FEELValue=1` Contado por defecto; `2` Crédito exige `dueTypeId` + `dueDate` salvo en `reopen`) y `purchase_order_read(catalog="dueTypes")`.
2. **Ciclo de estados (`StatusGroup=1`, no confundir con ventas)**:
   - `1 Activa`: crea el encabezado (`purchaseOrderDate` `YYYY-MM-DD`, `providerId`, negociación, opcionales `invoiceNumber`, `observations`). En una actualización posterior sobre `purchaseOrderId`, gestiona líneas de productos tipo 3 (`items[]`, `removeItemIds[]`; sin cantidades ni costos negativos; `unitaryCost` toma `PurchaseCost` del producto por defecto).
   - `21 Pedido`: `action="request"` desde `1` (requiere ≥1 línea). No altera el stock.
   - `2 Cerrada`: `action="close"` desde `1` (requiere ≥1 línea). **Suma entrada de stock (`E`)** para productos con `ManageStock=1` (no valida stock insuficiente porque incrementa inventario).
   - **Reabrir (`action="reopen"`, `confirm: true`)**: permitido desde `2 Cerrada` (**reversa salida de stock `S`**) o desde `21 Pedido` (sin cambio de stock) → vuelve a `1 Activa`.
   - **Archivar (`status="archived"`, `confirm: true`)**: permitido solo en `1 Activa` o `2 Cerrada` (si estaba cerrada, reversa el stock primero) → `3 Eliminada` (`Active=0`, irreversible). Si está en `21 Pedido`, reabre primero a `1`.
   - *Fuera de alcance*: facturar órdenes de compra (`Facturar`) no existe en MCP.

### 6. Reportes de existencias y movimientos kardex (`report_read`)

- `report_read(report="stock")`: informe completo de existencias (Pantalla 62), paginado (`hasMore`, `nextOffset`).
- `report_read(report="stock_inout", startDate, endDate, orderItemTypeId, productId|treatmentId)`: kardex de entradas y salidas (Pantalla 61); exige `orderItemTypeId=3` + `productId` (producto) o `orderItemTypeId=20` + `treatmentId` (tratamiento).

Para tablas detalladas de parámetros, permisos y reglas consulta:
- [Herramientas y permisos de inventario y compras](references/herramientas-y-permisos.md)
- [Reglas de impuestos, stock, BOM y órdenes de compra](references/reglas-inventario-y-compras.md)

## Manejo no bloqueante de permisos (RBAC en 2 capas)

El servidor MCP valida permisos por pantalla, operación y marcador `[mmd:*.delete]`; el backend clínico valida el `UserId` mapeado a la sesión para operaciones de compra y BOM. **Nunca reintentes una herramienta denegada.**

Rutas de degradación limpia:
- **Falta `report_read(report="stock")` (S62) o `stock_inout` (S61)** *(común en rol `4 Asistente`)*: sustituye el reporte de existencias por `stock_read` o `product_read` (ambos devuelven `ManageStock`, `StockUnits` y `StockUnitsAlert`) para identificar productos con stock bajo!
- **Falta `provider_read`/`purchase_order_read`/`purchase_order_write` (S57–S60)**: no abortes un análisis de reposición; calcula las cantidades sugeridas a comprar desde `stock_read`/`product_read` y entrega una **lista de pedido sugerido** para el encargado de compras.
- **Falta `Reabrir OC` (S59 Op 31)** o marcadores destructivos (`[mmd:product.delete]`, `[mmd:treatment.delete]`, `[mmd:provider.delete]`, `[mmd:purchaseorder.delete]`, `[mmd:purchaseorder.item.delete]`): evita archivar o eliminar líneas/BOM; mantén los cambios no destructivos posibles (editar cantidades/costos/encabezados) y entrega una **lista de delegación** con el ID exacto, pantalla y operación requerida para un Administrador.
- **Falta `stock_write` (S44 Op 2) pero tiene `product_read`/`stock_read`**: entrega el ajuste de inventario propuesto (`productId`, stock actual vs objetivo) para que bodega lo aplique.

## Confirmación obligatoria

Antes de ejecutar cualquier acción con `confirm: true` o con impacto directo en existencias/catálogos, muestra el resumen (clínica, IDs, productos, cantidades, efecto `E`/`S` en stock) y confirma con el usuario:
- `product_write(status="archived", confirm: true)` (irreversible).
- `treatment_write(status="archived", confirm: true)` (irreversible).
- `provider_write(status="archived", confirm: true)` (irreversible).
- `purchase_order_write`: `action="close"` (genera entrada de stock `E`), `action="reopen"` (`confirm: true`, reversa stock `S` si estaba cerrada), `status="archived"` (`confirm: true`, irreversible y reversa stock si estaba cerrada).
- `stock_write`: confirma ajustes manuales relevantes de `stockUnits` o cambios de `manageStock`.

## Límites de alcance y rutas en interfaz web

- **Ajustar umbral de alerta (`StockUnitsAlert`) o costo de compra base directamente en ficha avanzada / carga masiva**: `#!/Product/:0` / `#!/ProductAdmin`.
- **Registrar medicamentos de catálogo (`medicine_read/write`) antes de agregarlos al BOM de un tratamiento**: usa las herramientas de catálogos clínicos o `#!/Medicines/:0`.
- **Facturar órdenes de compra** o gestionar cuentas por pagar de proveedores: interfaz web (`#!/PurchaseOrder/:0`).
- **Ventas de productos y descuentos en caja**: usa la skill `matrixmd-ventas-y-facturacion`.
