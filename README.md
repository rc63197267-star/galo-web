# Agente IA Galo

Cliente móvil y backend remoto para usar Galo desde Android. Esta carpeta es
independiente de la extensión de VS Code y de la aplicación administrativa de
licencias existentes.

## Objetivo

El teléfono solo proporciona la interfaz Flutter y necesita internet. El
El backend remoto ejecuta el orquestador, Codex CLI autenticado con cuenta
ChatGPT, herramientas, Git, pruebas y compilaciones dentro de workers aislados.

La app no pide API keys. El usuario conecta su cuenta ChatGPT mediante el flujo
oficial de device code de Codex.

## Estado

- FASE 2: arquitectura y contratos definidos.
- FASE 3: backend remoto mínimo pendiente de implementación.
- No se copian claves privadas, tokens ni datos de proyectos a esta carpeta.

## Componentes

```text
agente-ia-galo/
├── backend/       API, autenticación, orquestador, workers y seguridad
├── contracts/     contratos JSON versionados
├── deploy/        Docker y configuración de despliegue
├── mobile/        aplicación Flutter Agente IA Galo
└── ARCHITECTURE.md
```

## Compatibilidad

El producto PC existente continúa en la raíz del repositorio. La app
`dispositivos/agente_admin_mobile` continúa administrando licencias y no se
convierte automáticamente en este cliente.