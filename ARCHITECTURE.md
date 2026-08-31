# Arquitectura definitiva — Agente IA Galo

## 1. Límites de los productos

| Producto | Función | Ejecución |
|---|---|---|
| Galo PC | Extensión para VS Code | PC del usuario + Python local |
| Agente IA Galo | Cliente de desarrollo móvil | Android + backend remoto |
| Agente IA Admin | Licencias y activación | Flutter Android offline |

Ninguno reemplaza ni borra a los otros.

## 2. Arquitectura de producción

```text
Flutter Android
  │ HTTPS REST / WebSocket
  ▼
API Galo
  ├── autenticación y sesiones
  ├── autorización por usuario/proyecto
  ├── proyectos, archivos, Git y artefactos
  ├── tareas y eventos persistentes
  └── aprobaciones
       ▼
Orquestador
  ├── análisis y planificación
  ├── ciclo de herramientas
  ├── Codex CLI oficial (cuenta ChatGPT)
  └── publicación del resultado
       ▼
Workers aislados
  ├── sandbox de proyecto
  ├── terminal y Git
  ├── pruebas
  └── builders (APK/web/etc.)
```

## 3. Decisiones de FASE 2

### API y eventos

- REST versionado bajo `/api/v1` para operaciones de consulta y comandos.
- WebSocket como canal principal de progreso, terminal y tareas.
- El cliente puede consultar `GET /api/v1/tasks/{id}/events` si pierde la
  conexión; los eventos tienen `sequence` para reanudar sin duplicados.
- Todas las respuestas incluyen `request_id` para trazabilidad.

### Identidad y secretos

- El backend autentica usuarios y emite sesiones de corta duración.
- Cada solicitud lleva el usuario autenticado; nunca se confía en un
  `user_id` enviado libremente por el cliente.
- La autenticación de Codex CLI vive únicamente en un `CODEX_HOME` privado del
  backend, separado por usuario y tratado como un secreto.
- El APK no contiene API keys, contraseñas, refresh tokens ni claves privadas
  de producción.

### Proyectos y almacenamiento

- Un proyecto pertenece a un usuario u organización.
- Las rutas siempre se resuelven dentro del workspace asignado por el backend.
- El repositorio persistente y el workspace efímero de una tarea son distintos.
- La memoria se particiona por `project_id`; no se comparte entre proyectos.

### Orquestación

Estados de tarea:

```text
queued → analyzing → planning → awaiting_approval → executing
       → testing → fixing → completed
       └──────────────────────────────→ failed/cancelled
```

Una tarea que modifica archivos debe emitir un plan antes de ejecutar cambios,
salvo que una política de proyecto permita ejecución automática. Comandos
peligrosos siempre requieren aprobación explícita.

### Sandbox

- Worker sin privilegios, sin acceso al socket Docker y con filesystem aislado.
- Red deshabilitada por defecto; se habilita solo por política y durante el
  tiempo mínimo necesario.
- Límites obligatorios de CPU, memoria, disco, procesos, salida y duración.
- Secretos inyectados temporalmente y nunca escritos al workspace.
- Eliminación del worker al finalizar la tarea, conservando solo el resultado
  aprobado.

### Git y compilación

- Git opera sobre una rama/snapshot de tarea.
- `commit`, `push`, `reset`, `revert` y borrados masivos exigen confirmación.
- Las compilaciones producen artefactos con hash, tamaño, logs y expiración.
- Las URLs de descarga son temporales y autorizadas por usuario/proyecto.

## 4. Flujo principal desde Android

1. El usuario inicia sesión.
2. Selecciona o crea un proyecto.
3. Escribe una tarea.
4. El backend crea `task_id` y emite progreso.
5. Galo analiza el proyecto y genera un plan.
6. Android muestra el plan y solicita aprobación.
7. El orquestador usa Codex CLI autenticado con ChatGPT y herramientas en el worker.
8. Se ejecutan pruebas y correcciones limitadas.
9. El backend devuelve cambios, logs y artefactos.
10. El usuario decide si hace commit/push.

## 5. Componentes de implementación

La primera implementación usará Python de biblioteca estándar para reducir
dependencias y facilitar el despliegue inicial. Se podrá sustituir el servidor
HTTP por otro framework cuando el contrato permanezca compatible.

```text
backend/
├── app.py                 # entrada de API
├── config.py              # configuración por entorno
├── auth/                  # sesiones y permisos
├── projects/              # proyectos y workspaces
├── tasks/                 # estados, eventos y cola
├── orchestrator/          # ciclo agente
├── tools/                 # archivos, terminal y Git
├── sandbox/               # políticas y ejecución aislada
├── codex/                 # conexión server-side
└── storage/               # persistencia
```

## 6. Criterios de aceptación

- Android puede iniciar sesión y consultar proyectos usando HTTPS.
- El teléfono no necesita Codex, Node, Python, Java, Docker ni Git.
- Una tarea puede recuperar eventos después de una desconexión.
- El backend rechaza acceso cruzado entre usuarios/proyectos.
- Un comando peligroso no se ejecuta sin aprobación.
- El worker no puede leer fuera de su workspace.
- La sesión Codex no aparece en APK, logs ni respuestas.
- Galo PC sigue compilando y funcionando independientemente.

La implementación inicial del worker solo valida el ciclo de aprobación y
produce eventos no destructivos. No debe confundirse con la ejecución productiva
de terminal, Git o Codex, que requiere el sandbox y el almacén de secretos.