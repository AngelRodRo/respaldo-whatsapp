#!/usr/bin/env python3
"""Copia WhatsApp desde un Android conectado por USB y lo ordena por contacto.

Antes de ejecutarlo:
  1. En WhatsApp activa la copia de seguridad cifrada de extremo a extremo con
     clave de 64 dígitos y haz un respaldo.
  2. Activa la depuración USB en el teléfono.
  3. Instala la librería de descifrado (Python 3.11 o superior):
     pip install wa-crypt-tools==0.1.0

Uso:
    python copiar_whatsapp.py --destino ~/respaldo_whatsapp
    python copiar_whatsapp.py --contacto "Ana" --contacto +18095550199

Al terminar, abre visor.html (en la carpeta de destino) para recorrer los chats.
El archivo visor.html debe estar junto a este script.

El resultado queda SIN CIFRAR en la carpeta de destino: no uses una que se
sincronice con la nube. La base de datos descifrada se borra al terminar.
"""
import argparse
import atexit
import contextlib
import getpass
import hashlib
import html
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import unicodedata
import zlib
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

# Carpetas donde WhatsApp guarda sus archivos (Android nuevo y antiguo).
CARPETAS_WHATSAPP = {
    "WhatsApp": [
        "/sdcard/Android/media/com.whatsapp/WhatsApp",
        "/sdcard/WhatsApp",
    ],
    "WhatsApp Business": [
        "/sdcard/Android/media/com.whatsapp.w4b/WhatsApp Business",
        "/sdcard/WhatsApp Business",
    ],
}

TIPOS = {
    "Imagenes": {".jpg", ".jpeg", ".png", ".gif", ".webp"},
    "Videos": {".mp4", ".3gp", ".mov", ".mkv", ".webm"},
    "Audios": {".opus", ".ogg", ".mp3", ".m4a", ".aac", ".amr", ".wav"},
}

ESTILO = """body{font-family:system-ui,sans-serif;max-width:720px;margin:auto;padding:16px;background:#efeae2}
.m{background:#fff;border-radius:8px;padding:8px 12px;margin:6px 60px 6px 0;white-space:pre-wrap;overflow-wrap:anywhere}
.yo{background:#d9fdd3;margin:6px 0 6px 60px}
small{color:#667;display:block}img,video{max-width:100%;max-height:360px;display:block}"""


# ---------- Teléfono ----------

def adb(*args):
    # adb responde en UTF-8; Windows usaría otra codificación por defecto.
    return subprocess.run(
        ["adb", *args], capture_output=True, encoding="utf-8", errors="replace"
    )


def shell(comando):
    return adb("shell", comando)


def comprobar_telefono():
    if not shutil.which("adb"):
        sys.exit(
            "No se encontró adb. macOS: brew install android-platform-tools. "
            "Windows: winget install Google.PlatformTools"
        )

    lineas = adb("devices").stdout.splitlines()[1:]
    estados = [l.split()[1] for l in lineas if len(l.split()) >= 2]

    if "unauthorized" in estados:
        sys.exit("Desbloquea el teléfono y acepta 'Permitir depuración USB'.")
    if estados.count("device") == 0:
        sys.exit("No hay ningún teléfono conectado. Revisa el cable y la depuración USB.")
    if estados.count("device") > 1:
        sys.exit("Hay más de un dispositivo conectado. Deja solo el teléfono.")


def existe(ruta, prueba="-d"):
    return shell(f"test {prueba} {shlex.quote(ruta)}").returncode == 0


def copiar(remoto, carpeta_local):
    """Copia un archivo o carpeta del teléfono. Devuelve True si salió bien."""
    carpeta_local.mkdir(parents=True, exist_ok=True)
    # -a conserva la fecha original de cada archivo.
    return subprocess.run(["adb", "pull", "-a", remoto, str(carpeta_local)]).returncode == 0


def nombre_seguro(nombre):
    """Nombre que Windows acepta y lo bastante corto para no exceder la ruta máxima."""
    limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nombre).rstrip(". ")
    if limpio == nombre and len(nombre.encode("utf-8", "replace")) <= 80:
        return nombre
    base, extension = os.path.splitext(limpio)
    base = base.encode("utf-8", "ignore")[:60].decode("utf-8", "ignore").rstrip(". ")
    # La huella evita que dos nombres recortados iguales se pisen.
    huella = hashlib.sha1(nombre.encode("utf-8", "replace")).hexdigest()[:6]
    return f"{base}~{huella}{extension[:12]}"


def ruta_local(relativa):
    return "/".join(nombre_seguro(parte) for parte in relativa.split("/"))


def copiar_archivo(raiz, local, relativa):
    """Copia un solo archivo. Devuelve True si salió bien."""
    destino = local / ruta_local(relativa)
    if (local / relativa).is_file() or destino.is_file():
        return True
    destino.parent.mkdir(parents=True, exist_ok=True)
    # adb escribe con un nombre simple y Python lo renombra después.
    temporal = destino.parent / "_copiando.tmp"
    if adb("pull", "-a", f"{raiz}/{relativa}", str(temporal)).returncode != 0:
        temporal.unlink(missing_ok=True)
        return False
    try:
        temporal.replace(destino)
    except OSError:
        temporal.unlink(missing_ok=True)
        return False
    return True


def completar_carpeta(raiz, local, carpeta, errores):
    """Copia uno por uno solo los archivos que faltan o quedaron incompletos."""
    salida = shell(
        f"find {shlex.quote(f'{raiz}/{carpeta}')} -type f -exec stat -c '%s %n' {{}} +"
    ).stdout
    if not salida:
        # Carpeta vacía o que no se pudo leer.
        if not (local / carpeta).exists():
            errores.append(f"{raiz}/{carpeta}")
        return
    nuevos = presentes = 0
    lineas = salida.splitlines()
    print(f"  {carpeta}: revisando {len(lineas)} archivos...", flush=True)
    for numero, linea in enumerate(lineas, 1):
        if numero % 500 == 0:
            print(f"    revisados {numero} de {len(lineas)}", flush=True)
        tamano, _, remoto = linea.partition(" ")
        relativa = remoto[len(raiz) + 1:]
        copias = [local / relativa, local / ruta_local(relativa)]
        if any(c.is_file() and c.stat().st_size == int(tamano) for c in copias):
            presentes += 1
            continue
        for incompleta in copias:
            if incompleta.is_file():
                incompleta.unlink()
        print(f"    [{numero}/{len(lineas)}] {remoto.rsplit('/', 1)[-1]}", flush=True)
        if copiar_archivo(raiz, local, relativa):
            nuevos += 1
        else:
            errores.append(remoto)
    print(f"  {carpeta}: {nuevos} copiados, {presentes} ya estaban")


def copiar_multimedia(raiz, local, errores):
    media = f"{raiz}/Media"
    for elemento in shell(f"ls -A {shlex.quote(media)}").stdout.splitlines():
        # Las carpetas ocultas (.Statuses, etc.) son caché; se omiten.
        if elemento.startswith("."):
            continue
        if (local / "Media" / elemento).exists():
            completar_carpeta(raiz, local, f"Media/{elemento}", errores)
        elif not copiar(f"{media}/{elemento}", local / "Media"):
            print(f"Falló la copia de '{elemento}'. Copiando lo que falta uno por uno...")
            completar_carpeta(raiz, local, f"Media/{elemento}", errores)


def leer_agenda():
    """Devuelve [(nombre, número)] desde la agenda del teléfono."""
    salida = shell(
        "content query --uri content://com.android.contacts/data/phones "
        "--projection display_name:data1"
    ).stdout
    agenda = []
    for linea in salida.splitlines():
        fila = re.match(r"Row: \d+ display_name=(.*), data1=(.*)$", linea)
        if fila:
            numero = re.sub(r"\D", "", fila.group(2)).lstrip("0")
            if numero:
                agenda.append((fila.group(1).strip(), numero))
    return agenda


def nombre_en_agenda(numero, agenda):
    exactos = [n for n, tel in agenda if tel == numero]
    if exactos:
        return exactos[0]
    # La agenda puede tener el número sin código de país.
    parecidos = {n for n, tel in agenda if len(tel) >= 8 and numero.endswith(tel)}
    return parecidos.pop() if len(parecidos) == 1 else None


# ---------- Descifrado ----------

def descifrar(cifrado, salida, clave):
    # Estas rutas sirven para la versión publicada (0.1.0) y las posteriores.
    from wa_crypt_tools.lib.db.dbfactory import DatabaseFactory
    from wa_crypt_tools.lib.key.keyfactory import KeyFactory

    llave = KeyFactory.new(clave)
    with open(cifrado, "rb") as f:
        respaldo = DatabaseFactory.from_file(f)
        datos = respaldo.decrypt(llave, f.read())
    datos = zlib.decompress(datos)
    if not datos.startswith(b"SQLite format 3"):
        raise ValueError("el resultado no es una base de datos")
    salida.write_bytes(datos)


def pedir_clave_y_descifrar(cifrado, salida, nombre):
    intentos = 0
    while intentos < 3:
        texto = getpass.getpass(
            f"\nClave de 64 dígitos de {nombre} (no se muestra; Enter para omitir): "
        )
        clave = re.sub(r"[\s-]", "", texto).lower()
        if not clave:
            return False
        intentos += 1
        if not re.fullmatch(r"[0-9a-f]{64}", clave):
            print(f"La clave tiene 64 caracteres (0-9 y a-f); escribiste {len(clave)}.")
            continue
        try:
            descifrar(cifrado, salida, clave)
            return True
        except Exception as error:
            print(f"No se pudo descifrar: {error}")
            print("Revisa la clave y que el respaldo se haya hecho después de activarla.")
    return False


# ---------- Chats ----------

def columnas(db, tabla):
    return {fila[1] for fila in db.execute(f"PRAGMA table_info({tabla})")}


def limpiar(nombre):
    """Quita caracteres que no se permiten en nombres de carpeta."""
    nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nombre)
    # Nombres cortos: Windows limita la ruta completa a unos 260 caracteres.
    nombre = nombre.encode("utf-8", "ignore")[:80].decode("utf-8", "ignore")
    # Windows no admite nombres que terminen en punto o espacio.
    return nombre.strip(". ") or "Sin nombre"


def buscar_archivo(local, ruta):
    """Localiza en la copia el archivo que menciona la base de datos."""
    posicion = (ruta or "").find("Media/")
    if posicion < 0:
        return None
    relativa = ruta[posicion:]
    archivo = (local / relativa).resolve()
    if not archivo.is_file():
        # Puede haberse guardado con un nombre adaptado.
        archivo = (local / ruta_local(relativa)).resolve()
    if (local / "Media").resolve() not in archivo.parents or not archivo.is_file():
        return None
    return archivo


def agregar_archivo(origen, carpeta):
    """Pone el archivo en la carpeta del contacto y devuelve su ruta relativa."""
    extension = origen.suffix.lower()
    if "Stickers" in str(origen):
        tipo = "Stickers"
    else:
        tipo = next((t for t, exts in TIPOS.items() if extension in exts), "Documentos")

    nombre = nombre_seguro(origen.name)
    destino = carpeta / tipo / nombre
    destino.parent.mkdir(exist_ok=True)
    contador = 2
    # Al repetir la copia se reutiliza el archivo que ya estaba en la carpeta.
    while (destino.exists() and not destino.samefile(origen)
           and destino.stat().st_size != origen.stat().st_size):
        base, sufijo = os.path.splitext(nombre)
        destino = carpeta / tipo / f"{base} ({contador}){sufijo}"
        contador += 1
    if not destino.exists():
        try:
            os.link(origen, destino)  # no duplica el espacio en disco
        except OSError:
            shutil.copy2(origen, destino)
    return destino.relative_to(carpeta).as_posix()


def etiqueta(ruta):
    url = quote(ruta)
    nombre = html.escape(Path(ruta).name)
    tipo = ruta.split("/")[0]
    if tipo in ("Imagenes", "Stickers"):
        return f'<a href="{url}"><img src="{url}" loading="lazy" alt="{nombre}"></a>'
    if tipo == "Audios":
        return f'<audio controls preload="none" src="{url}"></audio>'
    if tipo == "Videos":
        return f'<video controls preload="none" src="{url}"></video>'
    return f'<a href="{url}">{nombre}</a>'


def fecha(milisegundos):
    try:
        return datetime.fromtimestamp(milisegundos / 1000).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def generar_chats(ruta_db, local, agenda, indice, raiz, buscados, encontrados, errores):
    with contextlib.closing(sqlite3.connect(ruta_db)) as db:
        escribir_chats(db, local, agenda, indice, raiz, buscados, encontrados, errores)


def escribir_chats(db, local, agenda, indice, raiz, buscados, encontrados, errores):
    jids = {i: (u or "", s or "") for i, u, s in db.execute("SELECT _id, user, server FROM jid")}
    # WhatsApp usa identificadores "lid"; jid_map los relaciona con el número.
    mapa = {}
    if columnas(db, "jid_map"):
        mapa = dict(db.execute("SELECT lid_row_id, jid_row_id FROM jid_map"))

    def resolver(jid_id):
        return jids.get(mapa.get(jid_id, jid_id), ("", ""))

    def persona(usuario, servidor):
        if servidor != "s.whatsapp.net":
            return f"Sin número ({usuario})"
        nombre = nombre_en_agenda(usuario, agenda)
        return f"{nombre} (+{usuario})" if nombre else f"+{usuario}"

    # Varias filas de chat pueden ser la misma persona: se unen por identificador.
    chats = {}
    for chat_id, jid_id, asunto in db.execute("SELECT _id, jid_row_id, subject FROM chat"):
        usuario, servidor = resolver(jid_id)
        if servidor == "newsletter" or (usuario, servidor) == ("status", "broadcast"):
            continue
        titulo = f"Grupo - {asunto}" if asunto else persona(usuario, servidor)
        chats.setdefault((usuario, servidor), (titulo, []))[1].append(chat_id)

    pie = "mm.media_caption" if "media_caption" in columnas(db, "message_media") else "NULL"
    db.execute("CREATE INDEX IF NOT EXISTS copia_por_chat ON message(chat_row_id)")

    total_chats = total_mensajes = faltantes = 0
    usados = set()
    if buscados:
        elegidos = {}
        for (usuario, servidor), (titulo, ids) in chats.items():
            aciertos = [b for b in buscados if coincide(b, titulo, usuario, servidor)]
            if aciertos:
                encontrados.update(aciertos)
                elegidos[(usuario, servidor)] = (titulo, ids)
                print(f"  Elegido: {titulo}")
        chats = elegidos

    for titulo, ids in chats.values():
        marcas = ",".join("?" * len(ids))
        filas = db.execute(
            f"""SELECT m.from_me, m.timestamp, m.text_data, m.sender_jid_row_id,
                       mm.file_path, {pie}
                FROM message m
                LEFT JOIN message_media mm ON mm.message_row_id = m._id
                WHERE m.chat_row_id IN ({marcas})
                ORDER BY m.timestamp, m._id""",
            ids,
        ).fetchall()
        filas = [f for f in filas if f[2] or f[4] or f[5]]
        if not filas:
            continue

        base = limpiar(titulo)
        nombre, contador = base, 2
        while nombre.casefold() in usados:
            nombre, contador = f"{base} ({contador})", contador + 1
        usados.add(nombre.casefold())
        carpeta = local / "Contactos" / nombre
        carpeta.mkdir(parents=True, exist_ok=True)

        es_grupo = titulo.startswith("Grupo - ")
        mensajes = []
        with open(carpeta / "chat.html", "w", encoding="utf-8", errors="replace") as salida:
            salida.write(
                f'<!doctype html><meta charset="utf-8"><title>{html.escape(titulo)}</title>'
                f"<style>{ESTILO}</style><h1>{html.escape(titulo)}</h1>\n"
            )
            for de_mi, momento, texto, remitente, archivo, descripcion in filas:
                if de_mi:
                    autor = "Yo"
                elif es_grupo and remitente in jids:
                    autor = persona(*resolver(remitente))
                else:
                    autor = titulo
                partes = []
                adjunto = falta = None
                if archivo:
                    if buscados:
                        traer_archivo(raiz, local, archivo)
                    origen = buscar_archivo(local, archivo)
                    relativa = None
                    if origen:
                        try:
                            relativa = agregar_archivo(origen, carpeta)
                        except OSError:
                            errores.append(f"No se pudo poner en la carpeta del chat: {origen}")
                    if relativa:
                        partes.append(etiqueta(relativa))
                        # El visor está en la raíz de la copia.
                        adjunto = (carpeta / relativa).relative_to(local.parent).as_posix()
                    else:
                        faltantes += 1
                        falta = Path(archivo).name
                        partes.append(f"<i>[archivo no disponible: {html.escape(Path(archivo).name)}]</i>")
                cuerpo = texto or descripcion
                if cuerpo:
                    partes.append(html.escape(str(cuerpo)))
                mensajes.append({
                    "yo": bool(de_mi), "fecha": momento, "autor": autor,
                    "texto": str(cuerpo) if cuerpo else "", "archivo": adjunto, "falta": falta,
                })
                clase = "m yo" if de_mi else "m"
                salida.write(
                    f'<div class="{clase}"><small>{html.escape(autor)} · {fecha(momento)}</small>'
                    f'{"".join(partes)}</div>\n'
                )
        guardar_chat_visor(local.parent, indice, local.name, titulo, es_grupo, mensajes)
        total_chats += 1
        total_mensajes += len(filas)

    print(f"  {total_chats} chats, {total_mensajes} mensajes")
    if faltantes:
        print(f"  {faltantes} archivos ya no estaban en el teléfono")


# ---------- Filtro por contacto ----------

def simple(texto):
    """Minúsculas y sin tildes, para comparar nombres."""
    texto = unicodedata.normalize("NFD", texto.casefold())
    return "".join(c for c in texto if not unicodedata.combining(c))


def coincide(buscado, titulo, usuario, servidor):
    if re.fullmatch(r"[\d\s()+.-]+", buscado):
        numero = re.sub(r"\D", "", buscado).lstrip("0")
        return (
            servidor == "s.whatsapp.net" and len(numero) >= 7 and usuario.endswith(numero)
        )
    return bool(buscado.strip()) and simple(buscado.strip()) in simple(titulo)


def traer_archivo(raiz, local, ruta):
    """Copia del teléfono un solo archivo mencionado en la base de datos."""
    posicion = (ruta or "").find("Media/")
    if posicion < 0:
        return
    relativa = ruta[posicion:]
    if ".." not in relativa.split("/"):
        copiar_archivo(raiz, local, relativa)


# ---------- Visor ----------

def guardar_chat_visor(destino, indice, app, titulo, es_grupo, mensajes):
    """Guarda los mensajes de un chat para el visor y lo añade al índice."""
    datos = destino / "visor_datos"
    datos.mkdir(parents=True, exist_ok=True)
    numero = len(indice)
    (datos / f"{numero}.js").write_text(
        f"CARGAR({numero},{json.dumps(mensajes)});", encoding="utf-8"
    )
    ultimo = mensajes[-1]
    vista = ultimo["texto"] or ("Archivo adjunto" if ultimo["archivo"] or ultimo["falta"] else "")
    indice.append({
        "id": numero, "app": app, "nombre": titulo.removeprefix("Grupo - "),
        "grupo": es_grupo, "total": len(mensajes), "ultimo": ultimo["fecha"],
        "vista": vista[:80],
    })


def crear_visor(destino, indice):
    datos = destino / "visor_datos"
    datos.mkdir(parents=True, exist_ok=True)
    ordenados = sorted(indice, key=lambda c: c["ultimo"] or 0, reverse=True)
    (datos / "chats.js").write_text(f"window.CHATS={json.dumps(ordenados)};", encoding="utf-8")
    shutil.copy(Path(__file__).with_name("visor.html"), destino / "visor.html")


# ---------- Privacidad ----------

def borrar(ruta):
    """Elimina datos sensibles; también se usa si el script falla o se interrumpe."""
    try:
        if ruta.is_dir():
            shutil.rmtree(ruta)
        else:
            ruta.unlink(missing_ok=True)
    except OSError:
        print(f"\nIMPORTANTE: no se pudo borrar {ruta}. Contiene datos sin cifrar: bórralo a mano.")


def avisar_si_sincroniza(destino):
    nube = ("onedrive", "dropbox", "google drive", "mobile documents", "desktop", "documents")
    if any(parte.lower().startswith(nube) for parte in destino.parts):
        print(
            "\nAVISO: esa carpeta podría sincronizarse con la nube y subir tus chats sin "
            "cifrar. Pulsa Ctrl+C para cancelar y elige otra."
        )


# ---------- Principal ----------

def main():
    parser = argparse.ArgumentParser(description="Copia WhatsApp desde un Android.")
    parser.add_argument("--destino", help="carpeta donde guardar la copia")
    parser.add_argument(
        "--contacto", action="append", default=[], metavar="NOMBRE_O_NUMERO",
        help="copiar solo este chat (nombre o número); se puede repetir",
    )
    args = parser.parse_args()

    if not Path(__file__).with_name("visor.html").is_file():
        sys.exit("Falta visor.html: guárdalo en la misma carpeta que este script.")
    comprobar_telefono()
    try:
        import wa_crypt_tools  # noqa: F401
    except ImportError as error:
        sys.exit(f"Falta la librería de descifrado ({error}). Instálala con: pip install wa-crypt-tools==0.1.0")

    marca = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    destino = Path(args.destino or f"whatsapp_{marca}").expanduser().resolve()
    avisar_si_sincroniza(destino)
    errores = []
    encontrado = False
    agenda = None
    indice = []
    encontrados = set()

    for nombre, rutas in CARPETAS_WHATSAPP.items():
        raiz = next((r for r in rutas if existe(f"{r}/Media") or existe(f"{r}/Databases")), None)
        if not raiz:
            continue
        encontrado = True
        local = destino / nombre
        print(f"\n== {nombre}")

        # Primero el respaldo, para pedir la clave antes de la copia larga.
        ruta_db = None
        # El respaldo contiene todos los chats: con filtro no se conserva nada de él.
        if args.contacto:
            atexit.register(borrar, local / "Databases")
        remoto = f"{raiz}/Databases/msgstore.db.crypt15"
        if not existe(remoto, "-f"):
            print("No hay respaldo .crypt15: activa la clave de 64 dígitos y haz una copia en WhatsApp.")
        elif not copiar(remoto, local / "Databases"):
            errores.append(remoto)
        else:
            salida = local / "Databases" / "msgstore.db"
            atexit.register(borrar, salida)
            if pedir_clave_y_descifrar(local / "Databases" / "msgstore.db.crypt15", salida, nombre):
                ruta_db = salida
            else:
                print("Sin los chats no se puede filtrar: no se copia nada." if args.contacto
                      else "Se copiarán los archivos, pero no los chats.")

        # Con --contacto solo se traen, más abajo, los archivos de esos chats.
        if not args.contacto:
            print("\nCopiando archivos multimedia...")
            copiar_multimedia(raiz, local, errores)

        if ruta_db:
            print("\nOrganizando por contacto...")
            if agenda is None:
                agenda = leer_agenda()
                if not agenda:
                    print("No se pudo leer la agenda: las carpetas solo tendrán el número.")
            try:
                generar_chats(ruta_db, local, agenda, indice, raiz, args.contacto,
                              encontrados, errores)
            except sqlite3.Error as error:
                errores.append(f"{nombre}: no se pudo leer la base de datos ({error})")

    errores += [f"No se encontró ningún chat para: {b}"
                for b in args.contacto if b not in encontrados]

    if not encontrado:
        sys.exit("No se encontró la carpeta de WhatsApp en el teléfono.")

    if indice:
        crear_visor(destino, indice)
    print(f"\nListo: {destino}")
    if indice:
        print(f"Para ver los chats abre: {destino / 'visor.html'}")
    if errores:
        print("\nHubo problemas con:")
        for ruta in errores:
            print(f"  {ruta}")
        sys.exit(1)


if __name__ == "__main__":
    main()
