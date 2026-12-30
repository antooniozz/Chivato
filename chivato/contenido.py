"""Texto que hay dentro de ZIP, TAR, documentos de Office y bases de datos, sin descomprimir nada en el disco."""

import gzip
import html
import lzma
import re
import tarfile
import zipfile
import zlib

from . import bases

OFFICE = {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp"}
CONTAINERS = OFFICE | bases.EXTENSIONS | {".zip", ".tar", ".tgz", ".gz"}
# Un ZIP malicioso de unos KB puede ocupar gigas al abrirlo: de ahí los topes.
MAX_FILE, MAX_MEMBER, MAX_TOTAL, MAX_MEMBERS = 60 * 1024 * 1024, 5 * 1024 * 1024, 60 * 1024 * 1024, 5000
BROKEN = (zipfile.BadZipFile, tarfile.TarError, zlib.error, EOFError, NotImplementedError, RuntimeError, ValueError, KeyError,
          gzip.BadGzipFile, lzma.LZMAError)
_OFFICE_TEXT = re.compile(r"^(?:word/(?:document|comments|footnotes|header\d*|footer\d*)\.xml|xl/(?:sharedStrings|comments\d*)\.xml|"
                          r"ppt/(?:slides|notesSlides)/[^/]+\.xml|content\.xml)$")
_END = re.compile(r"</(?:w:p|a:p|si|text:p|text:h)>|<(?:w:br|w:cr|text:line-break)\b[^>]*>")
_TAG = re.compile(r"<[^>]+>")


def most(ext: str) -> int:
    """Hasta qué tamaño se abre. Una base de datos no se descomprime, así que puede ser mayor."""
    return bases.MAX_FILE if ext in bases.EXTENSIONS else MAX_FILE


def _zip(path: str, office: bool, wanted):
    """Los archivos que interesan de un ZIP o un documento, con topes de tamaño."""
    total = 0
    with zipfile.ZipFile(path) as z:
        for info in z.infolist()[:MAX_MEMBERS]:
            if info.is_dir() or info.flag_bits & 1 or info.file_size > MAX_MEMBER:
                continue  # carpeta, con contraseña o demasiado grande
            if not (_OFFICE_TEXT.match(info.filename) if office else wanted(info.filename)):
                continue
            with z.open(info) as member:
                data = member.read(MAX_MEMBER + 1)  # el tamaño que dice el ZIP puede ser mentira
            total += len(data)
            if len(data) > MAX_MEMBER or total > MAX_TOTAL:
                return
            yield info.filename, data


def _tar(path: str, wanted):
    """Los archivos que interesan de un TAR, comprimido o no, con los mismos topes."""
    total = 0
    with tarfile.open(path, "r|*") as t:
        for n, info in enumerate(t):
            total += info.size
            if n > MAX_MEMBERS or total > MAX_TOTAL:
                return
            if info.isfile() and info.size <= MAX_MEMBER and wanted(info.name):
                yield info.name, t.extractfile(info).read()


def _gzip(path: str):
    """El único archivo que lleva dentro un `.gz`."""
    with gzip.open(path) as f:
        data = f.read(MAX_MEMBER + 1)
    if len(data) <= MAX_MEMBER:
        yield re.split(r"[\\/]", path)[-1][:-3], data


def texts(path: str, ext: str, wanted, decode):
    """Da (nombre, texto) de cada archivo legible. `wanted(nombre)` dice cuáles interesan."""
    if ext in bases.EXTENSIONS:
        yield from bases.texts(path)
        return
    office = ext in OFFICE
    try:
        if office or ext == ".zip":
            found = _zip(path, office, wanted)
        elif ext == ".gz" and not path.lower().endswith(".tar.gz"):
            found = _gzip(path)
        else:
            found = _tar(path, wanted)
        for name, data in found:
            text = decode(data)
            if not text:
                continue
            if office:
                text = html.unescape(_TAG.sub("", _END.sub("\n", text)))
            yield name, text
    except BROKEN:
        return
