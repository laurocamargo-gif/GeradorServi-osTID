from .base import ProvedorIA, ErroIA
from .claude_local import ClaudeLocal


def criar_provedor(cfg) -> ProvedorIA:
    if cfg.provedor_ia == "claude_local":
        return ClaudeLocal(cfg.claude(), cfg.modelo_claude, cfg.timeout_ia_min * 60)
    from .. import segredo
    from .claude_api import MODELOS, ClaudeAPI
    if cfg.provedor_ia == "claude_api":
        return ClaudeAPI("anthropic", segredo.decifrar(cfg.api_chave),
                         MODELOS.get(cfg.api_qualidade, MODELOS["maxima"]), timeout_s=cfg.timeout_ia_min * 60)
    if cfg.provedor_ia == "foundry":
        return ClaudeAPI("foundry", segredo.decifrar(cfg.foundry_chave), cfg.foundry_implantacao.strip(),
                         cfg.foundry_endpoint, timeout_s=cfg.timeout_ia_min * 60)
    raise ErroIA(f"Provedor de IA não suportado: {cfg.provedor_ia}")
