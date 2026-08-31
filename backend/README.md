# Backend de Agente IA Galo

Este directorio contiene el backend remoto. Su responsabilidad es ejecutar el
trabajo pesado; Android nunca ejecutará Codex, Git, terminal ni compiladores
localmente: solo envía solicitudes al backend.

La implementación comienza en la FASE 3 usando los contratos de
`../contracts/`. Todo endpoint deberá aplicar autenticación, autorización por
proyecto, límites de recursos y registro de auditoría antes de llegar a un
worker.

## Ejecución local

```bash
python3 app.py --host 127.0.0.1 --port 8787
```

El estado de usuarios, proyectos y tareas se guarda en `backend/data/state.json`,
pero los tokens se mantienen solo en memoria y se invalidan al reiniciar. El
El worker de tareas actual es un `safe_noop`: procesa una tarea aprobada y emite
eventos, pero no ejecuta comandos ni modifica archivos. La terminal separada sí
permite ejecutar programas explícitamente permitidos dentro del workspace,
sin shell y con límites; esto sirve para probar código mientras se incorpora el
sandbox de producción.

## Conexión con IA mediante cuenta ChatGPT

El endpoint `POST /api/v1/codex/connect` inicia el flujo oficial de Codex CLI
con cuenta ChatGPT mediante device code. El backend devuelve la URL
`https://auth.openai.com/codex/device` y un código de un solo uso; el usuario
abre esa URL en su celular e inicia sesión con ChatGPT. Cada usuario tiene un
`CODEX_HOME` separado en el backend.

El endpoint `POST /api/v1/projects/{project_id}/chat` ejecuta `codex exec` con
esa sesión autenticada. Este producto no usa API keys: solo cuenta ChatGPT a
través del flujo oficial del Codex CLI.

El archivo de autenticación de cada cuenta se guarda dentro de su propio
`CODEX_HOME` remoto y se trata como una contraseña. Nunca se devuelve al móvil.

La persistencia actual guarda metadatos en JSON y nunca guarda tokens de sesión;
por eso todas las sesiones quedan invalidadas al reiniciar el proceso.