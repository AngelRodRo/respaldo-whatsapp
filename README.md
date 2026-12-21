# respaldo-whatsapp

Copia tu WhatsApp desde un Android conectado por USB (sin root), lo ordena por
contacto y genera un visor local para recorrer las conversaciones.

## Qué hace

- Copia fotos, videos, audios, notas de voz, documentos y stickers.
- Descifra el respaldo local con tu clave de 64 dígitos.
- Crea una carpeta por contacto o grupo, con su nombre y número.
- Genera `visor.html` para leer los chats en el navegador, sin internet.

Funciona con WhatsApp y WhatsApp Business.

## Requisitos

- Python 3.11 o superior
- ADB (`brew install android-platform-tools` en macOS)
- Un Android con la depuración USB activada

## Preparar el teléfono

1. En WhatsApp: *Ajustes → Chats → Copia de seguridad → Copia de seguridad
   cifrada de extremo a extremo*. Actívala con **clave de 64 dígitos** y haz un
   respaldo.
2. Activa la depuración USB, conecta el teléfono y acepta el permiso.

## Uso

Instalación (una sola vez):

```bash
python3 -m venv ~/wsp-venv
~/wsp-venv/bin/pip install wa-crypt-tools
```

Ejecución, desde la carpeta del proyecto:

```bash
~/wsp-venv/bin/python copiar_whatsapp.py --destino ~/Desktop/respaldo_whatsapp
```

El script pide la clave al ejecutarse y no la guarda. Con Enter se omiten los
chats y solo se copian los archivos.

Al terminar, abre `visor.html` **dentro de la carpeta de destino**.

## Resultado

```
respaldo_whatsapp/
├── visor.html
├── visor_datos/
└── WhatsApp/
    ├── Contactos/    # una carpeta por chat, con chat.html y sus archivos
    ├── Media/        # todos los archivos, por tipo
    └── Databases/    # respaldo original y descifrado
```

## Privacidad

- Úsalo solo con tu teléfono o con permiso de su dueño.
- El resultado queda **sin cifrar** en tu computadora.
- Nunca subas al repositorio la carpeta de destino ni tu clave.

## Estado

Probado con datos simulados. Falta probarlo con la librería de descifrado real y
con un respaldo de WhatsApp de verdad.

## Limitaciones

- Solo se copian los archivos que sigan en el teléfono.
- El visor no muestra reacciones, respuestas citadas ni fotos de perfil.

Proyecto personal, sin relación con WhatsApp ni Meta.
