# Estados de cita, disponibilidad y reglas de negocio de la agenda

## 1. Máquina de estados de `Appointments.StatusId`

| `StatusId` | Nombre | Cómo se alcanza en MCP | Reglas y restricciones |
| :---: | :--- | :--- | :--- |
| `2` | **Por Confirmar** | Valor por defecto al crear con `appointment_write` (si no se envía `statusId`). | Estado inicial de reserva. |
| `1` | **Confirmada** | `appointment_write(appointmentId, action='confirm', confirm=true)` o `statusId: 1` al crear/editar. | `action='confirm'` **solo funciona si la cita está en estado `2`** (`Only appointments with status Por Confirmar (StatusId 2) can be confirmed.`). |
| `3` | **Cancelada** | `appointment_write(appointmentId, statusId=3)`. | Exige `S4:O2` **y** `S4:O4 Cancelar`. Libera bloqueos de agenda. |
| `4` | **Atendida** | Lo asigna automáticamente `visit_write` en `matrixmd-historia-clinica` al guardar atención clínica. | Al entrar en atención se registra `OpenedAt` (hora Colombia). No debe modificarse desde agenda una vez cerrada con RDA. |
| `5` | **No Asistida** | `appointment_write(appointmentId, action='no_show', noAsistComment=..., confirm=true)` o `statusId: 5`. | Exige `S4:O30` y comentario obligatorio (`noAsistComment`). Registra `NoAsistDateTime`. |

## 2. Reglas de validación en `appointment_write`

- **Errores determinísticos:**
  - `Patient is not active.` → el paciente está archivado (`Active=0`) o no existe.
  - `unknown_type` → `appointmentTypeId` inexistente o inactivo.
  - `unknown_medic` → `medicId` inexistente o inactivo.
  - `medic_not_offering_type` → el tipo de cita tiene especialistas asignados en `AppointmentTypes_Medics` y este `medicId` no está incluido. Verifica primero con `medic_read(appointmentTypeId=...)`.
  - `medic_calendar_blocked` → existe un bloqueo aplicado en `Medics_Calendar` / `Calendar2DateBlocks` para ese especialista y franja. Revisa `availability_read(medicId, appointmentDate).dateBlocks` y elige una ventana en `suggestedWindows`.
  - Bloqueo IHCE (`La atención está cerrada y su RDA ya se generó...`) → la cita cerrada con RDA es inmutable en fecha, hora, paciente, especialista, tipo, estado, comentarios y `Active`.
- **Cálculo de `endTime`:**
  - Al crear, si `endTime` se omite, se calcula como `startTime + AppointmentTypes.Minutes`.
  - Al actualizar `startTime` o `appointmentTypeId` sin enviar `endTime`, se recalcula automáticamente con la duración del tipo de cita.
- **Sobre-agendamiento (overlaps):**
  - El personal **puede** agendar citas solapadas para un mismo especialista (`availability_read.uniquenessEnforced === false`).
  - Aun así, revisa `availability_read.existingAppointments` y advierte al usuario antes de crear un solapamiento.

## 3. Diferencias entre Agenda del Personal (`/mcp`) y Agenda Web Pública

| Aspecto | Agenda del Personal (`/mcp`) | Agenda Web Pública (`appointments-web` / `mcp-appointments`) |
| :--- | :--- | :--- |
| Catálogo visible | Todos los especialistas y tipos activos (`Active=1`) | Solo `PublishToAgendaWeb = 1` |
| Solapamiento del especialista | **Permitido** (respeta bloqueos aplicados) | **Prohibido** (estricto + grilla de 30 min) |
| Anticipación mínima | Sin mínimo de 2 horas | Mínimo **2 horas** desde hora Colombia (`America/Bogota`) |
| Festivos | No bloqueados en MCP (en Legacy Web según `SystemParams ParamId=14`) | Bloquean todos los espacios del día |
| Tope por paciente | Sin límite fijo | Máximo **2 citas futuras** activas por paciente |
| Estado al crear | Por defecto `2` (*Por Confirmar*) | Auto-confirmada `1` (*Confirmada*) |

## 4. Detalles de `medic_write`, `appointment_type_write`, `equipment_write` y `alert_write`

- **`medic_write` (campos permitidos vs. bloqueados):**
  - **Permitidos:** `roleId`, `comments`, `medicRegistration` (registro médico / ReTHUS), `professionalType`, `publishToAgendaWeb`, `responsibleMedicId` (no puede ser igual a `medicId`), `officeIds` (arreglo con ≥ 1 ID válido de `medic_read(medicId).offices`), `appointmentTypeIds` (cadena separada por `;`, ej. `"1;4;7"`).
  - **Bloqueados (`PERSONAL_PROFILE_LOCKED`):** nunca envíes `identificationTypeId`, `identification`, `name`/`firstName`, `lastName`, `gender`, `phone`, `email`, `birthDate` ni `address`.
- **Separadores de relaciones:**
  - `appointment_type_write`: `medicIds` y `equipmentIds` se unen con **punto y coma `;`**.
  - `medic_write`: `appointmentTypeIds` se une con **punto y coma `;`**.
  - `equipment_write`: `appointmentTypeIds` se une con **coma `,`**.
- **`alert_write` (modos implícitos sin enum `action`):**
  - Crear: sin `alertId` + `alertDescription` + `alertDateTime` (`yyyy-MM-dd HH:mm:ss`) + `userId` (siempre del selector `alert_read(catalog='users')`, nunca asumido).
  - Actualizar: `alertId` + cualquiera de `alertDescription` / `alertDateTime` / `userId`.
  - Confirmar lectura (`acknowledge`): `alertId` + **únicamente `alertStatus: true|false`** (si envías descripción o fecha entra en modo `update` y exige `S38:O2`).
  - Archivar: `alertId` + `status: "archived"` + `confirm: true`.
