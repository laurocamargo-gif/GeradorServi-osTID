"""Interface gráfica (PySide6)."""
import os
import subprocess
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSpinBox, QStackedWidget,
    QVBoxLayout, QWidget,
)

from . import __version__, marca
from .config import Config
from .documento import texto_abertura
from .ia import ErroIA, criar_provedor
from .ia.claude_local import ClaudeNaoEncontrado
from .pipeline import Interrompido, Pipeline
from .projeto import ETAPAS, Projeto

V, C = "#" + marca.VERMELHO, "#" + marca.CINZA
ESTILO = f"""
QWidget {{ font-family: {marca.FONTE}; font-size: 10pt; color: #333; }}
QMainWindow, QWidget#fundo {{ background: #FAFAFA; }}
QFrame#topo {{ background: white; border-bottom: 3px solid {V}; }}
QLabel#titulo {{ font-size: 15pt; font-weight: bold; color: {V}; }}
QLabel#sub {{ color: #777; }}
QLabel#secao {{ font-size: 11pt; font-weight: bold; color: {V}; margin-top: 6px; }}
QPushButton {{ background: white; border: 1px solid {C}; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {V}; color: {V}; }}
QPushButton:disabled {{ color: #AAA; border-color: #DDD; }}
QPushButton#primario {{ background: {V}; color: white; border: none; font-weight: bold; }}
QPushButton#primario:hover {{ background: #{marca.VERMELHO_ESCURO}; color: white; }}
QPushButton#primario:disabled {{ background: #D9A8A5; }}
QListWidget {{ background: white; border: 1px solid #DDD; }}
QListWidget::item {{ padding: 8px; border-bottom: 1px solid #EEE; }}
QListWidget::item:selected {{ background: #F6E5E4; color: #333; border-left: 4px solid {V}; }}
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {{ background: white; border: 1px solid #CCC; border-radius: 3px; padding: 4px; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {V}; }}
QProgressBar {{ border: 1px solid #DDD; border-radius: 3px; background: white; height: 14px; text-align: center; }}
QProgressBar::chunk {{ background: {V}; }}
QFrame#cartao {{ background: white; border: 1px solid #E2E2E2; border-left: 4px solid {V}; border-radius: 3px; }}
"""


def abrir_arquivo(caminho: Path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(caminho)))


def mostrar_erro_claude(pai, msg: str):
    """Mensagem com o passo a passo e um botão para copiar o comando de instalação."""
    caixa = QMessageBox(pai)
    caixa.setIcon(QMessageBox.Warning)
    caixa.setWindowTitle("Claude Code")
    caixa.setText(msg)
    caixa.setTextInteractionFlags(Qt.TextSelectableByMouse)
    bt = caixa.addButton("Copiar comando de instalação", QMessageBox.ActionRole)
    caixa.addButton(QMessageBox.Ok)
    caixa.exec()
    if caixa.clickedButton() is bt:
        QGuiApplication.clipboard().setText("irm https://claude.ai/install.ps1 | iex")


# ====================================================================== trabalhador
class Trabalhador(QObject):
    aviso = Signal(str, float)          # -1 = indeterminado
    terminou = Signal(str, str)         # (status, mensagem)  status: ok | parado | erro

    def __init__(self, projeto: Projeto, cfg: Config):
        super().__init__()
        self.pipe = Pipeline(projeto, cfg, lambda m, f=None: self.aviso.emit(m, -1.0 if f is None else f))

    def rodar(self):
        try:
            self.pipe.executar()
            self.terminou.emit("ok", "Documentação gerada.")
        except Interrompido as e:
            self.terminou.emit("parado", str(e))
        except ClaudeNaoEncontrado as e:
            self.terminou.emit("claude", str(e))
        except ErroIA as e:
            self.terminou.emit("erro", str(e))
        except Exception as e:
            traceback.print_exc()
            self.terminou.emit("erro", f"{type(e).__name__}: {e}")


# ====================================================================== diálogos
class DialogoConfig(QDialog):
    def __init__(self, cfg: Config, pai=None):
        super().__init__(pai)
        self.cfg = cfg
        self.setWindowTitle("Configurações")
        self.setMinimumWidth(560)
        f = QFormLayout(self)
        self.pasta = QLineEdit(cfg.pasta_projetos)
        bp = QPushButton("…"); bp.clicked.connect(self._escolher_pasta)
        h = QHBoxLayout(); h.addWidget(self.pasta); h.addWidget(bp)
        f.addRow("Pasta dos serviços:", h)
        self.provedor = QComboBox()
        self.provedor.addItem("Claude local (Claude Code instalado neste computador)", "claude_local")
        self.provedor.addItem("API da Anthropic (em breve)", "claude_api")
        self.provedor.model().item(1).setEnabled(False)
        f.addRow("Inteligência artificial:", self.provedor)
        self.claude = QLineEdit(cfg.caminho_claude)
        self.claude.setPlaceholderText(f"automático: {cfg.claude() or 'não encontrado no PATH'}")
        bcp = QPushButton("…"); bcp.clicked.connect(self._escolher_claude)
        bc = QPushButton("Testar"); bc.clicked.connect(self._testar)
        h = QHBoxLayout(); h.addWidget(self.claude); h.addWidget(bcp); h.addWidget(bc)
        f.addRow("Executável do Claude:", h)
        self.modelo = QLineEdit(cfg.modelo_claude)
        self.modelo.setPlaceholderText("padrão do Claude Code (ex.: opus, sonnet)")
        f.addRow("Modelo do Claude:", self.modelo)
        self.whisper = QComboBox()
        for m, d in (("base", "base – mais rápido"), ("small", "small – equilibrado (recomendado)"),
                     ("medium", "medium – mais preciso, mais lento"), ("large-v3", "large-v3 – máxima precisão")):
            self.whisper.addItem(d, m)
        self.whisper.setCurrentIndex(max(0, self.whisper.findData(cfg.modelo_whisper)))
        f.addRow("Transcrição (Whisper):", self.whisper)
        self.timeout = QSpinBox(); self.timeout.setRange(5, 120); self.timeout.setValue(cfg.timeout_ia_min)
        self.timeout.setSuffix(" min")
        f.addRow("Tempo máximo da IA:", self.timeout)
        self.ffmpeg = QLineEdit(cfg.caminho_ffmpeg); self.ffmpeg.setPlaceholderText("automático")
        f.addRow("Executável do ffmpeg:", self.ffmpeg)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok); bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _escolher_pasta(self):
        d = QFileDialog.getExistingDirectory(self, "Pasta dos serviços", self.pasta.text())
        if d:
            self.pasta.setText(d)

    def _escolher_claude(self):
        arq, _ = QFileDialog.getOpenFileName(self, "Executável do Claude Code", str(Path.home()),
                                             "Executáveis (claude.exe claude.cmd);;Todos (*.*)")
        if arq:
            self.claude.setText(arq)

    def _aplicar(self, cfg: Config):
        cfg.pasta_projetos = self.pasta.text().strip()
        cfg.provedor_ia = self.provedor.currentData()
        cfg.caminho_claude = self.claude.text().strip()
        cfg.modelo_claude = self.modelo.text().strip()
        cfg.modelo_whisper = self.whisper.currentData()
        cfg.timeout_ia_min = self.timeout.value()
        cfg.caminho_ffmpeg = self.ffmpeg.text().strip()

    def _testar(self):
        tmp = Config(**vars(self.cfg))
        self._aplicar(tmp)
        try:
            v = criar_provedor(tmp).verificar()
            QMessageBox.information(self, "Claude", f"Claude Code encontrado: {v}\n{tmp.claude()}")
        except ErroIA as e:
            mostrar_erro_claude(self, str(e))

    def _ok(self):
        self._aplicar(self.cfg)
        self.cfg.salvar()
        self.accept()


# ====================================================================== páginas
class PaginaNovo(QWidget):
    criar = Signal(str, str, str)

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        t = QLabel("Novo serviço"); t.setObjectName("titulo"); v.addWidget(t)
        s = QLabel("Grave um vídeo mostrando as telas e explicando o que precisa ser feito. "
                   "O programa transcreve o áudio, captura as telas e prepara a abertura, "
                   "a especificação em Word e os testes com critérios de aceite.")
        s.setWordWrap(True); s.setObjectName("sub"); v.addWidget(s)
        f = QFormLayout()
        self.video = QLineEdit(); self.video.setPlaceholderText("Selecione o vídeo (.mp4, .mkv, .avi, .mov…)")
        b = QPushButton("Procurar…"); b.clicked.connect(self._escolher)
        h = QHBoxLayout(); h.addWidget(self.video); h.addWidget(b)
        f.addRow("Vídeo:", h)
        self.nome = QLineEdit(); self.nome.setPlaceholderText("Ex.: Romaneio – Valor Frete obrigatório")
        f.addRow("Nome do serviço:", self.nome)
        self.solic = QLineEdit(); self.solic.setPlaceholderText("Quem pediu o serviço")
        f.addRow("Solicitante:", self.solic)
        v.addSpacing(10); v.addLayout(f)
        self.bt = QPushButton("Iniciar"); self.bt.setObjectName("primario")
        self.bt.clicked.connect(self._iniciar)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(self.bt); v.addSpacing(10); v.addLayout(h)
        v.addStretch()

    def _escolher(self):
        arq, _ = QFileDialog.getOpenFileName(self, "Vídeo do serviço", "",
                                             "Vídeos (*.mp4 *.mkv *.avi *.mov *.wmv *.webm);;Todos (*.*)")
        if arq:
            self.video.setText(arq)
            if not self.nome.text():
                self.nome.setText(Path(arq).stem)

    def _iniciar(self):
        if not Path(self.video.text()).is_file():
            QMessageBox.warning(self, "Vídeo", "Selecione um arquivo de vídeo válido.")
            return
        if not self.nome.text().strip():
            QMessageBox.warning(self, "Nome", "Informe um nome para o serviço.")
            return
        self.criar.emit(self.video.text(), self.nome.text().strip(), self.solic.text().strip())

    def limpar(self):
        for w in (self.video, self.nome, self.solic):
            w.clear()


class PaginaProjeto(QWidget):
    continuar = Signal()
    pausar = Signal()
    refazer = Signal(str)

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        self.titulo = QLabel(); self.titulo.setObjectName("titulo"); v.addWidget(self.titulo)
        self.sub = QLabel(); self.sub.setObjectName("sub"); self.sub.setWordWrap(True); v.addWidget(self.sub)
        sec = QLabel("Etapas"); sec.setObjectName("secao"); v.addWidget(sec)
        self.etapas = {}
        for chave, rot in ETAPAS:
            l = QLabel(); self.etapas[chave] = (l, rot); v.addWidget(l)
        v.addSpacing(8)
        self.msg = QLabel(); self.msg.setWordWrap(True); v.addWidget(self.msg)
        self.barra = QProgressBar(); self.barra.setTextVisible(False); v.addWidget(self.barra)
        h = QHBoxLayout()
        self.bt_cont = QPushButton("Continuar"); self.bt_cont.setObjectName("primario")
        self.bt_cont.clicked.connect(self.continuar)
        self.bt_pausa = QPushButton("Pausar"); self.bt_pausa.clicked.connect(self.pausar)
        self.bt_pasta = QPushButton("Abrir pasta")
        self.refazer_cb = QComboBox()
        for chave, rot in ETAPAS[1:]:
            self.refazer_cb.addItem(rot, chave)
        self.bt_refazer = QPushButton("Refazer a partir de:")
        self.bt_refazer.clicked.connect(lambda: self.refazer.emit(self.refazer_cb.currentData()))
        for w in (self.bt_cont, self.bt_pausa, self.bt_pasta):
            h.addWidget(w)
        h.addStretch(); h.addWidget(self.bt_refazer); h.addWidget(self.refazer_cb)
        v.addLayout(h)
        v.addStretch()
        self.projeto = None

    def mostrar(self, p: Projeto, rodando: bool):
        self.projeto = p
        self.titulo.setText(p.nome)
        sol = p.dados.get("solicitante") or "não informado"
        self.sub.setText(f"Solicitante: {sol}   •   Pasta: {p.pasta}")
        prox = p.proxima_etapa()
        erro = p.dados.get("erro")
        for chave, (l, rot) in self.etapas.items():
            if p.concluida(chave):
                l.setText(f"<span style='color:#2E7D32'>✔</span>  {rot}")
            elif erro and erro["etapa"] == chave:
                l.setText(f"<span style='color:{V}'>✖</span>  <b>{rot}</b> — erro")
            elif chave == prox:
                l.setText(f"<span style='color:{V}'>{'⏳' if rodando else '➜'}</span>  <b>{rot}</b>")
            else:
                l.setText(f"<span style='color:#BBB'>○</span>  <span style='color:#999'>{rot}</span>")
        if not rodando:
            if erro:
                self.msg.setText(f"<span style='color:{V}'><b>Parou com erro:</b> {erro['mensagem']}</span><br>"
                                 "Corrija o problema e clique em Continuar: o que já foi feito não será refeito.")
            elif prox:
                self.msg.setText("Progresso salvo. Clique em Continuar para seguir de onde parou.")
            else:
                self.msg.setText("Serviço concluído.")
            self.barra.setRange(0, 1); self.barra.setValue(1 if prox is None else 0)
        self.bt_cont.setEnabled(not rodando and prox is not None)
        self.bt_pausa.setEnabled(rodando)
        self.bt_refazer.setEnabled(not rodando)

    def progresso(self, msg: str, frac: float):
        self.msg.setText(msg)
        if frac < 0:
            self.barra.setRange(0, 0)
        else:
            self.barra.setRange(0, 100); self.barra.setValue(int(frac * 100))


class PaginaPerguntas(QWidget):
    salvar = Signal(dict, bool)

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        t = QLabel("Perguntas antes de gerar"); t.setObjectName("titulo"); v.addWidget(t)
        s = QLabel("O vídeo deixou estes pontos em aberto. Responda (ou use a sugestão) para que a "
                   "especificação e os testes fiquem completos. Você pode salvar e continuar depois.")
        s.setWordWrap(True); s.setObjectName("sub"); v.addWidget(s)
        self.area = QScrollArea(); self.area.setWidgetResizable(True); self.area.setFrameShape(QFrame.NoFrame)
        v.addWidget(self.area, 1)
        h = QHBoxLayout()
        b1 = QPushButton("Salvar e continuar depois"); b1.clicked.connect(lambda: self._salvar(False))
        b2 = QPushButton("Gerar documentação"); b2.setObjectName("primario"); b2.clicked.connect(lambda: self._salvar(True))
        h.addStretch(); h.addWidget(b1); h.addWidget(b2)
        v.addLayout(h)
        self.campos: dict[str, QPlainTextEdit] = {}

    def mostrar(self, perguntas: list[dict], respostas: dict):
        cont = QWidget(); cont.setObjectName("fundo")
        v = QVBoxLayout(cont)
        self.campos = {}
        for q in perguntas:
            c = QFrame(); c.setObjectName("cartao")
            cv = QVBoxLayout(c)
            l = QLabel(f"<b style='color:{V}'>{q['id']}</b>  <b>{q['pergunta']}</b>"); l.setWordWrap(True)
            m = QLabel(q["motivo"]); m.setWordWrap(True); m.setObjectName("sub")
            ed = QPlainTextEdit(respostas.get(q["id"], "")); ed.setFixedHeight(60)
            ed.setPlaceholderText(f"Sugestão: {q['sugestao']}")
            bs = QPushButton("Usar sugestão"); bs.clicked.connect(lambda _=False, e=ed, s=q["sugestao"]: e.setPlainText(s))
            hb = QHBoxLayout(); hb.addWidget(ed, 1); hb.addWidget(bs, 0, Qt.AlignTop)
            cv.addWidget(l); cv.addWidget(m); cv.addLayout(hb)
            v.addWidget(c)
            self.campos[q["id"]] = ed
        v.addStretch()
        self.area.setWidget(cont)

    def _salvar(self, finalizar: bool):
        resp = {k: e.toPlainText().strip() for k, e in self.campos.items()}
        if finalizar and any(not r for r in resp.values()):
            if QMessageBox.question(self, "Perguntas sem resposta",
                                    "Há perguntas sem resposta. Nelas será mantida a sugestão. Continuar?") != QMessageBox.Yes:
                return
        self.salvar.emit(resp, finalizar)


class PaginaResultado(QWidget):
    refazer = Signal(str)

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        self.titulo = QLabel(); self.titulo.setObjectName("titulo"); v.addWidget(self.titulo)
        sec = QLabel("1. Texto de abertura do serviço"); sec.setObjectName("secao"); v.addWidget(sec)
        s = QLabel("Copie e cole no campo \"Solicitante\" da aba Descrição. Pode ajustar o texto aqui antes de copiar.")
        s.setObjectName("sub"); s.setWordWrap(True); v.addWidget(s)
        self.texto = QPlainTextEdit(); self.texto.setMinimumHeight(200)
        v.addWidget(self.texto)
        h = QHBoxLayout()
        self.bt_copiar = QPushButton("Copiar texto"); self.bt_copiar.setObjectName("primario")
        self.bt_copiar.clicked.connect(self._copiar)
        h.addWidget(self.bt_copiar); h.addStretch(); v.addLayout(h)
        sec = QLabel("2. Detalhamento (anexo)"); sec.setObjectName("secao"); v.addWidget(sec)
        self.info_doc = QLabel(); self.info_doc.setWordWrap(True); v.addWidget(self.info_doc)
        h = QHBoxLayout()
        self.bt_doc = QPushButton("Abrir documento Word"); self.bt_doc.setObjectName("primario")
        self.bt_pasta = QPushButton("Abrir pasta")
        self.bt_regerar = QPushButton("Gerar o Word novamente")
        self.bt_regerar.clicked.connect(lambda: self.refazer.emit("documento"))
        self.bt_perg = QPushButton("Revisar respostas")
        self.bt_perg.clicked.connect(lambda: self.refazer.emit("respondido"))
        for w in (self.bt_doc, self.bt_pasta, self.bt_regerar, self.bt_perg):
            h.addWidget(w)
        h.addStretch(); v.addLayout(h)
        v.addStretch()
        self.projeto = None

    def mostrar(self, p: Projeto):
        self.projeto = p
        an = p.ler_json("ia/analise_final.json")
        self.titulo.setText(an["titulo"])
        arq = p.pasta / "saida" / "abertura.txt"
        self.texto.setPlainText(arq.read_text(encoding="utf-8") if arq.exists() else texto_abertura(an["abertura"]))
        doc = p.pasta / p.dados.get("documento", "")
        self.info_doc.setText(f"{doc.name}<br><span style='color:#777'>"
                              f"{len(an['regras'])} regras • {len(an['criterios'])} critérios de aceite • "
                              f"{len(an['casos_teste'])} casos de teste</span>")
        self.bt_perg.setVisible(bool((p.ler_json("ia/analise_inicial.json") or {}).get("perguntas")))

    def _copiar(self):
        QGuiApplication.clipboard().setText(self.texto.toPlainText())
        if self.projeto:
            (self.projeto.pasta / "saida" / "abertura.txt").write_text(self.texto.toPlainText(), encoding="utf-8")
        self.bt_copiar.setText("Copiado ✔")


# ====================================================================== janela
class Janela(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = Config.carregar()
        self.setWindowTitle(f"Gerador de Serviços TID {__version__}")
        if marca.icone().exists():
            self.setWindowIcon(QIcon(str(marca.icone())))
        self.resize(1150, 760)
        self.projeto: Projeto | None = None
        self.thread: QThread | None = None
        self.trab: Trabalhador | None = None

        raiz = QWidget(); raiz.setObjectName("fundo")
        rv = QVBoxLayout(raiz); rv.setContentsMargins(0, 0, 0, 0); rv.setSpacing(0)
        topo = QFrame(); topo.setObjectName("topo"); th = QHBoxLayout(topo); th.setContentsMargins(16, 10, 16, 10)
        logo = QLabel()
        if marca.logo().exists():
            logo.setPixmap(QPixmap(str(marca.logo())).scaledToHeight(42, Qt.SmoothTransformation))
        th.addWidget(logo)
        nome = QLabel("Gerador de Serviços"); nome.setStyleSheet(f"font-size:14pt;color:{C};margin-left:12px")
        th.addWidget(nome); th.addStretch()
        bcfg = QPushButton("Configurações"); bcfg.clicked.connect(self._config); th.addWidget(bcfg)
        rv.addWidget(topo)

        corpo = QHBoxLayout(); corpo.setContentsMargins(12, 12, 12, 12)
        esq = QVBoxLayout()
        bn = QPushButton("+  Novo serviço"); bn.setObjectName("primario"); bn.clicked.connect(self._novo)
        esq.addWidget(bn)
        l = QLabel("Serviços salvos"); l.setObjectName("secao"); esq.addWidget(l)
        self.lista = QListWidget(); self.lista.setFixedWidth(300)
        self.lista.itemClicked.connect(self._selecionar)
        esq.addWidget(self.lista)
        corpo.addLayout(esq)

        self.paginas = QStackedWidget()
        self.p_novo = PaginaNovo(); self.p_novo.criar.connect(self._criar)
        self.p_proj = PaginaProjeto()
        self.p_proj.continuar.connect(self._executar)
        self.p_proj.pausar.connect(self._pausar)
        self.p_proj.refazer.connect(self._refazer)
        self.p_proj.bt_pasta.clicked.connect(lambda: self.projeto and abrir_arquivo(self.projeto.pasta))
        self.p_perg = PaginaPerguntas(); self.p_perg.salvar.connect(self._respostas)
        self.p_res = PaginaResultado(); self.p_res.refazer.connect(self._refazer)
        self.p_res.bt_doc.clicked.connect(lambda: abrir_arquivo(self.projeto.pasta / self.projeto.dados["documento"]))
        self.p_res.bt_pasta.clicked.connect(lambda: abrir_arquivo(self.projeto.pasta))
        for p in (self.p_novo, self.p_proj, self.p_perg, self.p_res):
            w = QWidget(); lw = QVBoxLayout(w); lw.setContentsMargins(20, 6, 20, 6); lw.addWidget(p)
            self.paginas.addWidget(w)
        corpo.addWidget(self.paginas, 1)
        rv.addLayout(corpo, 1)
        self.setCentralWidget(raiz)
        self._carregar_lista()

    # ---------------------------------------------------------- lista
    def _carregar_lista(self, selecionar: Path | None = None):
        self.lista.clear()
        for p in Projeto.listar(self.cfg.pasta_projetos):
            it = QListWidgetItem(f"{p.nome}\n{p.descricao_status()}")
            it.setData(Qt.UserRole, str(p.pasta))
            self.lista.addItem(it)
            if selecionar and Path(selecionar) == p.pasta:
                self.lista.setCurrentItem(it)

    def _selecionar(self, it: QListWidgetItem):
        if self._rodando():
            QMessageBox.information(self, "Em andamento", "Pause o serviço atual antes de abrir outro.")
            return
        self.projeto = Projeto.abrir(it.data(Qt.UserRole))
        self._mostrar_projeto()

    def _mostrar_projeto(self):
        p = self.projeto
        prox = p.proxima_etapa()
        if prox is None:
            self.p_res.mostrar(p); self._pagina(self.p_res)
        elif prox == "respondido":
            an = p.ler_json("ia/analise_inicial.json")
            self.p_perg.mostrar(an["perguntas"], p.dados.get("respostas", {})); self._pagina(self.p_perg)
        else:
            self.p_proj.mostrar(p, self._rodando()); self._pagina(self.p_proj)

    def _pagina(self, w):
        self.paginas.setCurrentWidget(w.parentWidget())

    # ---------------------------------------------------------- ações
    def _novo(self):
        if self._rodando():
            QMessageBox.information(self, "Em andamento", "Pause o serviço atual antes de iniciar outro.")
            return
        self.lista.clearSelection(); self.p_novo.limpar(); self._pagina(self.p_novo)

    def _criar(self, video, nome, solic):
        try:
            self.projeto = Projeto.criar(self.cfg.pasta_projetos, nome, video, solic)
        except OSError as e:
            QMessageBox.critical(self, "Erro", f"Não foi possível criar o projeto: {e}")
            return
        self._carregar_lista(self.projeto.pasta)
        self._executar()

    def _executar(self):
        if self._rodando() or not self.projeto:
            return
        self.thread = QThread()
        self.trab = Trabalhador(self.projeto, self.cfg)
        self.trab.moveToThread(self.thread)
        self.thread.started.connect(self.trab.rodar)
        self.trab.aviso.connect(self.p_proj.progresso)
        self.trab.aviso.connect(lambda *_: self.p_proj.mostrar(self.projeto, True))
        self.trab.terminou.connect(self._fim)
        self.p_proj.mostrar(self.projeto, True)
        self._pagina(self.p_proj)
        self.thread.start()

    def _pausar(self):
        if self.trab:
            self.p_proj.progresso("Pausando… (a etapa em andamento será descartada)", -1)
            self.trab.pipe.cancelar()

    def _fim(self, status: str, msg: str):
        self.thread.quit(); self.thread.wait()
        self.thread = None; self.trab = None
        self.projeto = Projeto.abrir(self.projeto.pasta)
        self._carregar_lista(self.projeto.pasta)
        self._mostrar_projeto()
        if status == "claude":
            mostrar_erro_claude(self, msg)
        elif status == "erro":
            QMessageBox.warning(self, "Erro", f"{msg}\n\nO progresso até aqui foi salvo.")

    def _respostas(self, resp: dict, finalizar: bool):
        Pipeline(self.projeto, self.cfg).salvar_respostas(resp, finalizar)
        self._carregar_lista(self.projeto.pasta)
        if finalizar:
            self._executar()
        else:
            QMessageBox.information(self, "Salvo", "Respostas salvas. Você pode continuar depois pela lista de serviços.")

    def _refazer(self, etapa: str):
        if not self.projeto:
            return
        rot = dict(ETAPAS)[etapa]
        if QMessageBox.question(self, "Refazer", f"Refazer a partir de \"{rot}\"? "
                                "As etapas seguintes serão geradas novamente.") != QMessageBox.Yes:
            return
        self.projeto.reabrir_a_partir(etapa)
        self._carregar_lista(self.projeto.pasta)
        if etapa == "respondido":
            self._mostrar_projeto()
        else:
            self._executar()

    def _config(self):
        if DialogoConfig(self.cfg, self).exec():
            self._carregar_lista()

    def _rodando(self) -> bool:
        return self.thread is not None

    def closeEvent(self, ev):
        if self._rodando():
            if QMessageBox.question(self, "Sair", "Há uma etapa em andamento. Pausar e sair? "
                                    "O que já foi concluído fica salvo.") != QMessageBox.Yes:
                ev.ignore(); return
            self.trab.pipe.cancelar()
            self.thread.quit(); self.thread.wait(15000)
        ev.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(ESTILO)
    w = Janela(); w.show()
    sys.exit(app.exec())
