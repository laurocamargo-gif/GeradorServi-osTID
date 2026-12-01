"""Configurações do usuário, gravadas em %APPDATA%/GeradorServicosTID/config.json."""
import json
import os
import shutil
from dataclasses import dataclass, asdict, field
from pathlib import Path


def pasta_app() -> Path:
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    p = Path(base) / "GeradorServicosTID"
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class Config:
    pasta_projetos: str = field(default_factory=lambda: str(Path.home() / "Documents" / "Servicos TID"))
    provedor_ia: str = "claude_local"       # futuramente: "claude_api"
    caminho_claude: str = ""                # vazio = procurar "claude" no PATH
    modelo_claude: str = ""                 # vazio = padrão do Claude Code
    modelo_whisper: str = "small"           # tiny | base | small | medium | large-v3
    pasta_modelos_whisper: str = field(default_factory=lambda: str(pasta_app() / "modelos"))
    caminho_ffmpeg: str = ""                # vazio = ffmpeg embutido ou do PATH
    timeout_ia_min: int = 20

    @classmethod
    def carregar(cls) -> "Config":
        arq = pasta_app() / "config.json"
        cfg = cls()
        if arq.exists():
            try:
                dados = json.loads(arq.read_text(encoding="utf-8"))
                for k, v in dados.items():
                    if hasattr(cfg, k):
                        setattr(cfg, k, v)
            except (OSError, ValueError):
                pass
        return cfg

    def salvar(self) -> None:
        (pasta_app() / "config.json").write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    def ffmpeg(self) -> str:
        if self.caminho_ffmpeg:
            return self.caminho_ffmpeg
        from .marca import pasta_assets
        nome = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        embutido = pasta_assets().parent / "bin" / nome
        if embutido.exists():
            return str(embutido)
        return shutil.which("ffmpeg") or "ffmpeg"

    def claude(self) -> str | None:
        if self.caminho_claude:
            return self.caminho_claude
        return shutil.which("claude")
