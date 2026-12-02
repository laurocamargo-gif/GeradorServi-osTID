"""Testes sem IA real e sem modelo Whisper: usam um vídeo sintético e a análise de exemplo."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from docx import Document

from gerador import documento, pipeline, video
from gerador.config import Config
from gerador.ia.base import ProvedorIA
from gerador.pipeline import Interrompido, Pipeline
from gerador.projeto import Projeto

FIX = Path(__file__).parent / "fixture_romaneio"
FFMPEG = shutil.which("ffmpeg")
precisa_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="ffmpeg não instalado")


@pytest.fixture
def video_sintetico(tmp_path) -> Path:
    """6 s de vídeo: 2 s cinza, 2 s com um 'menu' pequeno aberto, 2 s com outra tela."""
    v = tmp_path / "teste.mp4"
    subprocess.run([
        FFMPEG, "-y", "-f", "lavfi", "-i", "color=c=gray:s=640x360:d=6",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
        "-vf", "drawbox=x=50:y=40:w=60:h=40:color=white:t=fill:enable='between(t,2,4)',"
               "drawbox=x=0:y=0:w=640:h=360:color=navy:t=fill:enable='gte(t,4)'",
        "-shortest", "-pix_fmt", "yuv420p", str(v)], check=True, capture_output=True)
    return v


def test_projeto_salva_e_retoma(tmp_path, video_sintetico):
    p = Projeto.criar(str(tmp_path / "proj"), "Teste: serviço/1", str(video_sintetico), "Fulano")
    assert p.proxima_etapa() == "transcrito"
    p.concluir("transcrito")
    p.concluir("telas")
    p2 = Projeto.abrir(p.pasta)                      # reabrir do disco
    assert p2.proxima_etapa() == "analisado"
    p2.reabrir_a_partir("telas")
    assert Projeto.abrir(p.pasta).dados["concluidas"] == ["importado", "transcrito"]
    assert [x.nome for x in Projeto.listar(str(tmp_path / "proj"))] == ["Teste: serviço/1"]


@precisa_ffmpeg
def test_selecao_de_telas_detecta_menu_pequeno(video_sintetico):
    t = video.selecionar_momentos(FFMPEG, video_sintetico)
    assert any(2.0 <= x <= 3.0 for x in t), t        # menu pequeno
    assert any(4.0 <= x <= 5.0 for x in t), t        # troca de tela


def test_documento_a_partir_da_analise(tmp_path):
    an = json.loads((FIX / "ia" / "analise_final.json").read_text(encoding="utf-8"))
    destino = documento.gerar(an, FIX / "telas", tmp_path / "fig",
                              json.loads((FIX / "video.json").read_text(encoding="utf-8")),
                              tmp_path / "saida" / "doc.docx")
    d = Document(destino)
    texto = "\n".join(p.text for p in d.paragraphs)
    assert an["titulo"] in texto
    assert "1. Contexto e objetivo" in texto
    assert "Critérios de aceite" in texto and "Casos de teste" in texto
    assert "abertura" not in texto.lower() and "Transcrição" not in texto
    sec = d.sections[0]
    assert abs(sec.left_margin.cm - 1.27) < 0.01 and abs(sec.top_margin.cm - 1.27) < 0.01
    normal = d.styles["Normal"].paragraph_format
    assert normal.line_spacing == 1.5 and normal.alignment == 3   # 3 = justificado
    assert len(d.inline_shapes) == sum(1 for p in an["passos"] if p["figura"])
    assert len(list((tmp_path / "fig").glob("*.png"))) == len(d.inline_shapes)


def test_figura_ignora_coordenadas_invalidas(tmp_path):
    tela = next((FIX / "telas").glob("*.png"))
    fig = {"tela": tela.name, "legenda": "x", "recorte": [5000, 5000, 6000, 6000], "destaques": [[-10, -10, 3, 3]]}
    out = documento.montar_figura(tela, fig, tmp_path / "f.png")
    assert out.exists()


class IAFalsa(ProvedorIA):
    nome = "falsa"

    def __init__(self):
        self.chamadas = []

    def verificar(self):
        return "ok"

    def gerar_json(self, prompt, esquema, pasta_trabalho, log):
        self.chamadas.append(prompt)
        arq = "analise_inicial.json" if len(self.chamadas) == 1 else "analise_final.json"
        return json.loads((FIX / "ia" / arq).read_text(encoding="utf-8"))


@precisa_ffmpeg
def test_pipeline_completo_com_pausa_nas_perguntas(tmp_path, video_sintetico, monkeypatch):
    ia = IAFalsa()
    monkeypatch.setattr(pipeline, "criar_provedor", lambda cfg: ia)
    monkeypatch.setattr(pipeline.transcricao, "transcrever",
                        lambda *a, **k: [{"inicio": 0.0, "fim": 5.0, "texto": "teste de fala"}])
    cfg = Config(pasta_projetos=str(tmp_path / "proj"), caminho_ffmpeg=FFMPEG)
    p = Projeto.criar(cfg.pasta_projetos, "Romaneio", str(video_sintetico), "Maria")

    with pytest.raises(Interrompido):
        Pipeline(p, cfg).executar()
    p = Projeto.abrir(p.pasta)
    assert p.proxima_etapa() == "respondido"
    assert list((p.pasta / "telas").glob("*.png")) and (p.pasta / "transcricao.json").exists()

    Pipeline(p, cfg).salvar_respostas({"P01": "Sim"}, finalizar=False)   # salvar e continuar depois
    p = Projeto.abrir(p.pasta)
    assert p.proxima_etapa() == "respondido" and p.dados["respostas"] == {"P01": "Sim"}

    Pipeline(p, cfg).salvar_respostas({"P01": "Sim"}, finalizar=True)
    Pipeline(p, cfg).executar()
    p = Projeto.abrir(p.pasta)
    assert p.proxima_etapa() is None
    assert (p.pasta / p.dados["documento"]).exists()
    assert "Solicitante: Maria" in (p.pasta / "saida" / "abertura.txt").read_text(encoding="utf-8")
    assert "Sim" in ia.chamadas[1]                   # resposta chegou à IA


def test_localiza_claude_fora_do_path(tmp_path, monkeypatch):
    from gerador import config
    monkeypatch.setattr(config.shutil, "which", lambda nome: None)
    monkeypatch.setattr(config.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData" / "Roaming"))
    assert config.localizar_claude() is None
    exe = tmp_path / ".local" / "bin" / "claude.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    assert config.localizar_claude() == str(exe)


def test_excluir_servico(tmp_path, video_sintetico, monkeypatch):
    enviados = []
    import send2trash
    monkeypatch.setattr(send2trash, "send2trash", lambda caminho: enviados.append(caminho))
    base = str(tmp_path / "proj")
    p = Projeto.criar(base, "Apagar", str(video_sintetico))
    p.excluir()                                       # padrão: vai para a Lixeira
    assert enviados == [str(p.pasta)]
    p.excluir(definitivo=True)
    assert not p.pasta.exists() and Projeto.listar(base) == []
