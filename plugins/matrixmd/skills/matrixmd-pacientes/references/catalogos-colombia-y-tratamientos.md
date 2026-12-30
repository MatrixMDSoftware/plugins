# Catálogos de Colombia, reglas IHCE y tratamientos del paciente

> Consulta siempre los IDs reales del tenant con `clinic_list_read` — nunca asumas IDs fijos en clínicas con catálogos personalizados.

## 1. Tipos de identificación en Colombia (`clinic_list_read(list='identificationTypes')`)

Los 14 tipos activos estándar en MatrixMD (nota: `RE` está inactivo por defecto):

| Código | Descripción | Longitud máx. | Código FEEL/DIAN | Uso habitual |
| :--- | :--- | :---: | :---: | :--- |
| `CC` | Cédula de ciudadanía | 10 | 13 | Adultos colombianos |
| `TI` | Tarjeta de identidad | 11 | 12 | Menores 7–17 años |
| `RC` | Registro civil | 11 | 11 | Menores < 7 años |
| `CE` | Cédula de extranjería | 6 | 22 | Extranjeros residentes |
| `PA` | Pasaporte | 16 | 41 | Extranjeros no residentes |
| `PT` | Permiso por protección temporal | 20 | 48 | Migrantes con PPT |
| `PE` | Permiso Especial de Permanencia | 15 | 47 | Migrantes con PEP |
| `DE` | Documento extranjero | 20 | 42 | Identificación extranjera |
| `NI` | NIT | 20 | 31 | Persona jurídica / facturación |
| `CD` | Carné diplomático | 16 | — | Cuerpo diplomático |
| `SC` | Salvoconducto | 16 | — | Trámite migratorio |
| `NV` | Certificado de nacido vivo | 9 | — | Recién nacidos sin RC |
| `AS` | Adulto sin identificar | 10 | — | Urgencias/RIPS sin documento |
| `MS` | Menor sin identificar | 12 | — | Urgencias/RIPS menor sin doc. |

## 2. Otros catálogos colombianos (`clinic_list_read`)

- **`genders`:** `M` (Masculino), `F` (Femenino), `I` (Indeterminado o Intersexual). El backend recorta espacios y compara sin distinción de mayúsculas.
- **`organizationTypes` (DIAN):** `Persona natural` (predeterminado en `patient_create_basic`), `Persona jurídica`, `Gran contribuyente`, `Otros`.
- **`regimeTypes` (DIAN):** `No responsable de IVA` (predeterminado en `patient_create_basic`), `Impuesto sobre las ventas – IVA`.
- **`residenceAreas` (DANE/RIPS):** `Urbana` (`02`), `Rural` (`01`).
- **`states` → `cities`:** `cities` exige `stateId`; el servidor rechaza con `city_not_in_state` si la ciudad no pertenece al departamento.
- **`affiliateTypes`:** `Cotizante` (`1`), `Beneficiario` (`2`), `Adicional` (`3`).
- **`patientTypes` (Tipo de usuario SGSSS / RIPS 2275):**
  - `01` Contributivo cotizante
  - `02` Subsidiado / Contributivo beneficiario (distingue por descripción en el catálogo)
  - `03` Contributivo adicional
  - `04` Particular
  - `05` No afiliado
  - `06` Especial o Excepción cotizante / `07` Especial o Excepción beneficiario
  - `08` Personas privadas de la libertad (Fondo Nacional de Salud)
  - `09` Tomador / Amparado ARL
  - `10` Tomador / Amparado SOAT
  - `11` Tomador / Amparado Planes voluntarios de salud (pólizas / medicina prepagada)
- **`bloodGroups`:** `O-`, `O+`, `A-`, `A+`, `B-`, `B+`, `AB-`, `AB+`.
- **`maritalStatuses`:** `SOL`, `CAS`, `UNI`, `SEP`, `VIU`.
- **`eps`:** listado de EPS/EAPB activas del tenant (para vincular `epsId`).

## 3. Reglas de nombres en 4 partes (IHCE) y validación

- **4 partes IHCE:** `FirstName`, `SecondName`, `FirstLastName`, `SecondLastName`.
  - En `patient_create_basic`, puedes pasar las 4 partes explícitamente (tienen prioridad y componen `Name` y `LastName`).
  - En `patient_write` (`create`/`update`), el servidor divide automáticamente `patientName` y `lastName` en sus 4 partes.
- **Parámetro de identificación (`SystemParams ParamId=10`):** cuando vale `1`, `patient_create_basic` exige `identificationTypeId` + `identification` en pareja.
- **Errores típicos y recuperación:**
  - `An active patient with this identification already exists.` → busca con `patient_read(query=identification)` y reutiliza o actualiza ese `patientId`.
  - `city_not_in_state` → vuelve a listar `clinic_list_read(list='cities', stateId=...)` con el departamento correcto.
  - `unknown_*` (`unknown_eps`, `unknown_gender`, etc.) → consulta el catálogo exacto con `clinic_list_read` y reenvía el ID/código activo.

## 4. Ciclo de vida de paquetes de tratamientos del paciente

1. **Crear asignación (`patient_treatment_write` sin `patientsTreatmentsId`):**
   - Requiere `patientId` activo, `treatmentId` activo, `startDate` (`YYYY-MM-DD`) y `scheduledAppointments >= 0`.
   - `medicines` y `removeMedicineIds` **están prohibidos en creación**.
   - Si omites `cost`, el sistema copia `Treatments.Cost` sin exigir `S7:O18`.
2. **Configurar medicamentos del paquete (`patient_treatment_write` con `patientsTreatmentsId`):**
   - Inserta medicamentos con `medicines: [{ medicineId, quantity }]` o actualiza con `medicines: [{ patientsTreatmentsMedicinesId, quantity }]`.
   - Retirar líneas con `removeMedicineIds` exige `[mmd:patient.treatment.delete]`.
3. **Seguimiento de sesiones y finalización:**
   - `patient_treatment_read(patientsTreatmentsId)` muestra `CompletedAppointments`, `ScheduledAppointments`, `FinishTreatmentDisabled`, `medicines` (`QuantityScheduled`, `QuantityDispensed`, `QuantityRemaining`) y `sessions` ejecutadas (solo lectura).
   - Ejecutar/reversar sesiones, entregar medicamentos y finalizar (`treatment_finish`) se realizan desde la atención de cita (`matrixmd-historia-clinica` → `visit_write`).
   - Una vez establecida `EndDate` (tratamiento finalizado), el registro queda **bloqueado contra edición y archivo**.
