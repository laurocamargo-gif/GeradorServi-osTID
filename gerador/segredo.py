"""Guarda chaves de API criptografadas no config.json.

No Windows usa a DPAPI (CryptProtectData): o texto cifrado só pode ser aberto pelo mesmo
usuário do Windows, no mesmo computador. Em outros sistemas (usados só em desenvolvimento
e testes) o valor é apenas codificado, sem proteção real.
"""
import base64
import os

PREFIXO_DPAPI = "dpapi:"
PREFIXO_B64 = "b64:"


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    _crypt32 = ctypes.windll.crypt32
    _kernel32 = ctypes.windll.kernel32
    _ENTROPIA = b"GeradorServicosTID"

    def _blob(dados: bytes) -> _BLOB:
        buf = ctypes.create_string_buffer(dados, len(dados))
        return _BLOB(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))

    def _dpapi(dados: bytes, cifrar: bool) -> bytes:
        entrada, entropia, saida = _blob(dados), _blob(_ENTROPIA), _BLOB()
        f = _crypt32.CryptProtectData if cifrar else _crypt32.CryptUnprotectData
        ok = f(ctypes.byref(entrada), None, ctypes.byref(entropia), None, None, 0x01, ctypes.byref(saida))
        if not ok:
            raise OSError("Não foi possível " + ("proteger" if cifrar else "abrir") + " a chave (DPAPI).")
        try:
            return ctypes.string_at(saida.pbData, saida.cbData)
        finally:
            _kernel32.LocalFree(saida.pbData)


def cifrar(texto: str) -> str:
    if not texto:
        return ""
    dados = texto.encode("utf-8")
    if os.name == "nt":
        return PREFIXO_DPAPI + base64.b64encode(_dpapi(dados, True)).decode()
    return PREFIXO_B64 + base64.b64encode(dados).decode()


def decifrar(guardado: str) -> str:
    if not guardado:
        return ""
    try:
        if guardado.startswith(PREFIXO_DPAPI):
            return _dpapi(base64.b64decode(guardado[len(PREFIXO_DPAPI):]), False).decode("utf-8")
        if guardado.startswith(PREFIXO_B64):
            return base64.b64decode(guardado[len(PREFIXO_B64):]).decode("utf-8")
    except Exception:
        return ""          # chave de outro usuário/computador: precisa ser informada de novo
    return ""
