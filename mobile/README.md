# Cliente móvil Agente IA Galo

La app Flutter Android se creó aquí como un proyecto nuevo. No reemplaza
`/home/adan/proyectodeferia/dispositivos/agente_admin_mobile`, que conserva el
flujo administrativo de licencias y sus datos.

El cliente móvil solo usará HTTPS/WebSocket en producción y almacenará como
máximo una sesión local protegida. El permiso de HTTP claro está limitado al
APK debug para probar contra `127.0.0.1`/LAN; debe eliminarse en una build de
producción. No incluirá Codex, Node.js, Python, Java, Docker, Git, API keys ni
claves privadas. La conexión ChatGPT se completa mediante el código temporal
que muestra el backend al pulsar **Conectar con ChatGPT**. La URL del servicio
se fija al compilar con `--dart-define=GALO_SERVICE_URL=https://tu-dominio`; no
se pide al usuario.

## Prueba rápida con el backend local

En una terminal, inicia el backend:

```bash
cd /home/adan/proyectodeferia/agente-ia-galo/backend
python3 app.py --host 0.0.0.0 --port 8787
```

Después ejecuta la app en un emulador Android. Usa la URL
`http://10.0.2.2:8787`. En un teléfono físico conectado a la misma red Wi-Fi,
usa la IP LAN del ordenador, por ejemplo `http://192.168.1.20:8787`.

Una vez creado un proyecto, escribe un archivo `check.py` mediante la API o
desde la funcionalidad de archivos y ejecuta `python3 check.py` desde
**Terminal segura**. Las órdenes con shell, `rm`, `sudo`, Docker, pipes,
redirecciones y Git de escritura se rechazan.