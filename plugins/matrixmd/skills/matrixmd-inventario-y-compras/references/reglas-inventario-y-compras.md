# Reglas de Impuestos, Existencias, BOM y Órdenes de Compra

## 1. Cálculo de precios con impuestos (`product_write` y `treatment_write`)

- **Grupos de impuestos (`clinic_list_read(list="taxes", taxGroupId=...)`)**:
  - `taxGroupId = 1`: **IVA** (`ivaTaxId`)
  - `taxGroupId = 2`: **INC** (`incTaxId`)
- **Fórmula de derivación tributaria**:
  - `BaseCost = Cost / (1 + IVA% + INC%)`
  - En creación, basta con enviar `cost` **o** `baseCost`; el servidor calcula el faltante.
  - Si envías ambos (`cost` y `baseCost`) y no cumplen la relación tributaria, el backend devuelve `inconsistent_prices`.
  - En actualización, si cambias `ivaTaxId` o `incTaxId` sin enviar `baseCost`, MatrixMD mantiene `Cost` y recalcula `BaseCost`.
  - Pasar `ivaTaxId: null` o `incTaxId: null` en actualización elimina de raíz el impuesto asociado (`ProductTaxes`).
- **Errores comunes**:
  - `unknown_tax`: el ID no existe, está inactivo o pertenece al grupo tributario equivocado.
  - `inconsistent_prices`: `cost` y `baseCost` no cuadran con los impuestos seleccionados.

## 2. Invariantes de existencias (`stock_write` y movimientos automáticos)

- `ManageStock = false`: el producto no controla inventario; **cualquier intento de actualizar `stockUnits` en ese estado es rechazado**. Habilita `manageStock: true` antes o en la misma llamada.
- `stockUnits` debe ser entero `>= 0`.
- **Dónde se descuenta o suma stock automáticamente**:
  - **Órdenes de compra (`purchase_order_write`)**:
    - `action="close"` (`1 → 2`): **Entrada (`E`)** de `Quantity` por cada línea tipo 3 con `ManageStock=1`.
    - `action="reopen"` desde `2 Cerrada` (`2 → 1`): **Salida (`S`)** que reversa el ingreso.
    - `status="archived"` desde `2 Cerrada`: reversa el stock antes de marcar `Active=0, StatusId=3`.
  - **Órdenes de venta (`sale_order_write`)**:
    - `action="close"` o `action="invoice"` desde `1`/`4`: **Descuenta** productos tipo 3 (`ManageStock=1`) **y** productos del BOM de tratamientos tipo 2 (`Treatments_Products.TreatmentProductQuantity × Quantity`). Si algún producto quedaría `< 0`, la venta se bloquea.
    - `action="reopen"` o `action="void"`: reversa los descuentos de stock.
  - **Tratamientos en cita (`visit_write`)**:
    - `action="session_execute"` puede aplicar stock de productos de tratamiento según configuración; `treatment_write` solo define la plantilla BOM.
- **Alertas de stock bajo**: compara `StockUnits <= StockUnitsAlert` en los resultados de `stock_read` / `product_read`.

## 3. Reglas de Proveedores (`provider_write`)

- **Tipos de identificación válidos**: **únicamente `1` (CC — Cédula de Ciudadanía) y `13` (NIT)**. Cualquier otro `identificationTypeId` es rechazado.
- **Identificación obligatoria**: `PurchaseOrders` exige que el proveedor esté `Active = 1` y tenga `Identification` no vacía.
- **Sin reactivación**: `status="archived"` (`Active=0`) es permanente.

## 4. Ciclo de Estados de Órdenes de Compra (`purchase_order_write`)

| `StatusId` | Nombre | Operaciones permitidas | Impacto en stock |
| :---: | :--- | :--- | :--- |
| `1` | **Activa** | Editar encabezado, agregar/editar/eliminar líneas tipo 3 (`items`, `removeItemIds`), `action="request"` (`21`), `action="close"` (`2`), `status="archived"` (`3`). | Ninguno aún. |
| `21` | **Pedido** | Solo `action="reopen"` (`confirm: true` → `1`). No permite editar líneas ni archivar directo. | Ninguno (`request` y `reopen` desde `21` no mueven stock). |
| `2` | **Cerrada** | `action="reopen"` (`confirm: true` → `1`) o `status="archived"` (`confirm: true` → `3`). No permite editar líneas. | `close` suma stock (`E`); `reopen` o `archive` desde `2` reversan stock (`S`). |
| `3` | **Eliminada** | Estado terminal (`Active = 0`, irreversible). | Stock ya reversado si venía de `2`. |

### Reglas de negociación y líneas
- `negotiationTypeId`: por defecto Contado (`FEELValue = 1`). Si se elige Crédito (`FEELValue = 2`), **`dueTypeId` y `dueDate` (`YYYY-MM-DD`) son obligatorios** (excepto al ejecutar `action="reopen"`).
- `items`: solo líneas tipo 3 (productos activos). `quantity >= 0` (def `1`), `unitaryCost >= 0` (def `Products.PurchaseCost`).
- Cerrar (`close`) o pasar a pedido (`request`) una orden sin ítems devuelve `'La orden no tiene items en el detalle.'`.

## 5. Kardex de Entradas y Salidas (`report_read(report="stock_inout")`)

- Parámetros obligatorios: `startDate` (`YYYY-MM-DD`), `endDate` (`YYYY-MM-DD`), `orderItemTypeId`:
  - `3` (Producto) → requiere `productId`.
  - `20` (Tratamiento) → requiere `treatmentId`.
- Paginado (`limit` def 50, máx 200; verifica `hasMore` y `nextOffset`).
