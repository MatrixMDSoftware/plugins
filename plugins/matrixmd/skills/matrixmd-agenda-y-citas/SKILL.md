---
name: matrixmd-agenda-y-citas
description: Gestiona agenda clínica del personal, disponibilidad de especialistas, reserva, reprogramación, confirmación, cancelación, inasistencias (no-show), tipos de cita, especialistas, sedes, consultorios, equipos y alertas del día en MatrixMD vía MCP. Úsala para scheduling, appointments, agendas, calendar availability, specialists/medics, appointment types, consulting rooms, equipment y staff alerts. No cubre el portal público de autoagendamiento, ni el registro completo de pacientes (usa matrixmd-pacientes), ni la atención clínica/historia (usa matrixmd-historia-clinica), ni consentimientos (usa matrixmd-consentimientos), ni facturación (usa matrixmd-ventas-y-facturacion).
---

# Agenda, Citas, Recursos y Alertas de MatrixMD

Opera la agenda interna de la clínica (`Calendario de Citas`), los catálogos de tipos de cita, especialistas, consultorios y equipos, y las alertas operativas del equipo (`Alertas del Día` / `Alertas`), respetando los bloqueos de especialistas, el bloqueo clínico IHCE y los permisos de cada perfil.

## 1. Conexión MCP y arranque

- **Servidor MCP incluido:** `matrixmd` (Streamable HTTP `https://mcp.matrixmdsoftware.com/mcp`, OAuth 2.0 PKCE + DCR, alcance `mcp.tenant`). En instalaciones independientes (`npx skills`), configura este servidor MCP antes de invocar herramientas.
- **Arranque estándar:**
  1. `whoami` para verificar usuario/alcance si es necesario.
  2. `tenant_list` para obtener el `tenantslug` autorizado (primer argumento en toda herramienta clínica).
  3. `permissions_list(tenantslug)` al iniciar flujos con múltiples escrituras o inmediatamente tras cualquier `permission_denied`.

## 2. Flujo de negocio real

### A. Agendar una cita del personal (`/mcp` ≠ agenda pública)
1. **Identifica al paciente:** necesitas un `patientId` activo (si falta buscarlo o crearlo, coordina con `matrixmd-pacientes`).
2. **Selecciona el tipo de cita (`appointment_type_read`):** consulta `list`/`search` (devuelve `appointmentTypeId`, `description`, `Minutes`, `color`, `medicIds`) o `get` (incluye `Cost`, `BaseCost`, impuestos, `equipmentIds`, `PublishToAgendaWeb`).
3. **Selecciona un especialista habilitado (`medic_read`):** pasa `appointmentTypeId` en `medic_read` para aplicar el mismo filtro que la agenda (`AppointmentTypes_Medics`). Si el tipo tiene especialistas asignados, cualquier otro especialista fallará con `medic_not_offering_type`.
4. **Consulta horarios y bloqueos (`availability_read`, opcional pero recomendado):** pasa `medicId`, `appointmentDate` (`YYYY-MM-DD`) y opcionalmente `appointmentTypeId`. Devuelve `weeklyWindows`, `dateBlocks` (bloqueos aplicados de Calendar 2.0 / `Medics_Calendar`), `existingAppointments`, `suggestedWindows` y `uniquenessEnforced: false`.
   - **Regla clave de agenda del personal:** a diferencia de la agenda web pública (que exige no solapamiento, mínimo 2 h de anticipación y máximo 2 citas futuras), **el calendario interno permite citas solapadas para el mismo especialista**, pero **SÍ rechaza bloqueos aplicados del especialista** con `medic_calendar_blocked` al crear, reprogramar o reactivar. Avisa si hay solapamiento con `existingAppointments`, sin bloquear innecesariamente.
5. **Crea la cita (`appointment_write` sin `appointmentId`):** requiere `patientId`, `medicId`, `appointmentDate` (`YYYY-MM-DD`), `startTime` y `appointmentTypeId`. Si omites `endTime`, el backend lo calcula con `AppointmentTypes.Minutes`. Por defecto nace en estado `2` (*Por Confirmar*).

### B. Consultar, reprogramar, confirmar, cancelar, no-show y archivar
1. **Consultar agenda (`appointment_read`):**
   - `appointmentId` → detalle; `query` → búsqueda por ID, comentarios o nombre del paciente; sin ambos → lista filtrable por `patientId`, `from`, `to` (`YYYY-MM-DD`).
   - **Gotcha:** `appointment_read` en modo `list` **no acepta `medicId`**. Para ver la agenda de un especialista en un día usa `availability_read(medicId, appointmentDate)` (incluye `existingAppointments`), o lista con `from`+`to` y filtra por `MedicId`.
2. **Ciclo de estados (`Statuses`):**
   - `2` **Por Confirmar** → `1` **Confirmada** mediante `appointment_write(appointmentId, action='confirm', confirm=true)` (**solo válido desde estado `2`**).
   - `3` **Cancelada**: `appointment_write(appointmentId, statusId=3)` (exige además permiso `Cancelar`).
   - `5` **No Asistida**: `appointment_write(appointmentId, action='no_show', noAsistComment=..., confirm=true)` (exige `noAsistComment` no vacío y permiso `No Asistida`).
   - `4` **Atendida**: la fija automáticamente el módulo clínico (`matrixmd-historia-clinica` → `visit_write`). No existe estado separado de «En sala / Check-in»; se maneja con estado `1` (*Confirmada*), comentarios o alertas del día.
3. **Bloqueo clínico IHCE:** si la cita ya fue cerrada con snapshot RDA (`IsClosed=1` + `SnapshotKey`), `appointment_write` bloquea cambios de paciente, especialista, fecha, hora, tipo, comentarios, estado, no-show y archivo.
4. **Brechas Web UI (fuera de MCP):** eventos recurrentes vinculados a consultorios, festivos (`SystemParams ParamId=14`), control de solapamiento de equipos (`Appointments_Equipment`) y configuración de segmentos/bloqueos de Calendar 2.0 se gestionan en Legacy Web.

### C. Administrar especialistas, tipos de cita, sedes, consultorios y equipos
1. **Especialistas (`medic_read` / `medic_write`):**
   - **Creación prohibida en MCP y SPA:** `medic_write` solo actualiza o archiva (`status: "archived"`, `confirm: true`, sin reactivación).
   - **Gotcha crítico (`PERSONAL_PROFILE_LOCKED`):** `medic_write` rechaza cualquier campo de identidad personal (`name`, `lastName`, `identificationTypeId`, `identification`, `gender`, `phone`, `email`, `birthDate`, `address`), porque esos datos se administran en la cuenta del usuario. Envía únicamente campos de configuración clínica: `roleId`, `comments`, `medicRegistration`, `professionalType`, `publishToAgendaWeb`, `responsibleMedicId` (≠ sí mismo), `officeIds` (≥ 1 sede; consúltalas en `medic_read(medicId).offices`) y `appointmentTypeIds` (separados por `;`).
2. **Tipos de cita (`appointment_type_write`):** crear exige `appointmentTypeDescription`, `minutes >= 1` y `cost` (o `baseCost`). `medicIds` y `equipmentIds` van separados por `;`. Archivar (`confirm: true`, sin reactivación) limpia impuestos y relaciones con especialistas.
3. **Sedes (`office_read`), Consultorios (`consulting_room_read`/`write`) y Equipos (`equipment_read`/`write`):** consulta y mantiene el catálogo de consultorios y equipos (en `equipment_write`, `appointmentTypeIds` se une por coma `,`). Nota: `office_read` depende de pantalla RIPS (`S29:O1`, y `S29:O20` para ver todas las sedes en lugar de solo la sede de sesión).

### D. Alertas del día y entregas de turno (`alert_read`, `alert_write`)
- `alert_read()` devuelve **solo las alertas de hoy del usuario autenticado** (usa `unread: true` para pendientes). `alert_read(alertId)` lee una alerta; `alert_read(catalog='users')` lista usuarios activos (sin contraseña) para asignar alertas.
- `alert_write` sin `alertId` crea alerta (`alertDescription`, `alertDateTime` en formato `yyyy-MM-dd HH:mm:ss` y `userId` explícito del destinatario). Para **marcar como leída/confirmada**, envía **únicamente** `{ tenantslug, alertId, alertStatus: true|false }` (sin descripción, fecha ni `userId`) para disparar el modo `acknowledge`.

Consulta tablas completas en [Herramientas y permisos](references/herramientas-y-permisos.md) y [Estados y reglas de agenda](references/estados-y-reglas-agenda.md).

## 3. Manejo no bloqueante de permisos (RBAC)

- **Nunca reintentes una llamada con `permission_denied`.** Inspecciona `allowedOnThisScreen` / `permissions_list(tenantslug)` y aplica la degradación correspondiente:
  1. **Médico (`Rol 3`) o Solo Lectura (`Rol 2`) sin `Calendario / Editar` (`S4:O2`):** tienen lectura (`appointment_read`, `availability_read`, `medic_read`, `appointment_type_read`). Revisa disponibilidad y conflictos, arma la solicitud exacta (paciente, especialista, tipo, fecha/hora) y **delégala vía `alert_write`** (si tiene `S38:O2`) o entrégala lista para recepción (`Asistente` / `Administrador`).
  2. **Asistente (`Rol 4`) sin `Establecer Cita como No Asistida` (`S4:O30`):** si `action='no_show'` es denegado, registra el motivo en `comments` vía `appointment_write` (o cancela con `statusId: 3` si el protocolo de la clínica lo indica y tiene `S4:O4`) y señala que requiere `Calendario de Citas / Establecer Cita como No Asistida` (op 30).
  3. **Sin `Cancelar` (`S4:O4`) o sin `[mmd:appointment.delete]`:** no reintentes cancelar ni archivar; deja el comentario/aviso y escala con el `appointmentId` exacto.
  4. **Sin `Reportes RIPS / Ver` (`S29:O1`) para `office_read`:** usa **`medic_read(medicId)`** (solo exige `S4:O1`) para consultar las sedes configuradas (`offices`).
  5. **Sin `Alertas / Editar` (`S38:O2`) pero con `Alertas del Día / Editar` (`S37:O2`):** puedes confirmar/leer tus alertas enviando **solo** `alertId` + `alertStatus`, sin intentar crear/editar alertas de otros usuarios; para entregas de turno genera un resumen textual listo para copiar.
  6. **Sin permisos de administración de catálogos (`S11:O2`, `S24:O2`, `S54:O1/O2`, `S9001:O1/O2`):** continúa el agendamiento con los tipos de cita y especialistas ya existentes (`appointment_type_read` y `medic_read` solo piden `S4:O1`).

## 4. Confirmación obligatoria

Solicita confirmación explícita al usuario **antes** de ejecutar:
- `appointment_write` con `action='confirm'`, `action='no_show'` o `status: "archived"|"active"` (todos exigen `confirm: true`), o cambio a `statusId: 3` (*Cancelada*).
- Archivar un tipo de cita (`appointment_type_write`), especialista (`medic_write`), consultorio (`consulting_room_write`), equipo (`equipment_write`) o alerta (`alert_write`) con `status: "archived"` y `confirm: true` (**irreversibles**, sin reactivación).
- Reprogramar una cita cuando exista solapamiento en `availability_read.existingAppointments` (informa el conflicto y confirma antes de guardar).
