# Despliegue de Agente IA Galo

## Despliegue del servicio remoto

La imagen contiene Python, Git y el Codex CLI oficial. El usuario final no
necesita PC: solo necesita la app y conexión a internet. Las sesiones de Codex
se guardan en el volumen `galo-data`, separadas por usuario.

Desde la raíz `/home/adan/proyectodeferia/agente-ia-galo`:

```bash
docker build -f deploy/Dockerfile -t agente-ia-galo:dev .
docker run --rm -p 8787:8787 -v galo-data:/var/lib/galo/data agente-ia-galo:dev
```

Para dejarlo persistente:

```bash
docker compose -f deploy/docker-compose.yml up -d --build
curl http://127.0.0.1:8787/api/v1/health
```

Para producción, poner un reverse proxy TLS delante del puerto 8787 y usar un
dominio real. No exponer HTTP directamente a internet. El APK se compila con
la URL de ese dominio, que no se muestra al usuario:

```bash
flutter build apk --release \
  --dart-define=GALO_SERVICE_URL=https://api.tu-dominio.com
```

Después el usuario pulsa **Entrar y conectar Codex**, abre la URL oficial de
device code e inicia sesión con ChatGPT. No copies `auth.json` entre usuarios.

No se deben guardar credenciales reales en este directorio. El proveedor cloud,
el dominio, DNS, TLS y la cuenta de ChatGPT deben configurarse manualmente por
el propietario del servicio.