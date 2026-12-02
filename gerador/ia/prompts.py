"""Instruções enviadas à IA. Ficam em um só lugar para ajustar o padrão da TID com facilidade."""
import json

PADRAO_TID = """
Padrão de abertura de serviço da TID (campo "Solicitante" da aba Descrição do sistema interno):
- Propósito: uma frase com o objetivo do serviço, começando por verbo no infinitivo.
- Solicitante: nome de quem pediu (use o informado pelo usuário; se não houver, "[informar]").
- Caminho: o caminho de menus no sistema, separado por " > " (ex.: Financeiro > Conciliação Bancária > Movimentos > Créditos/Entradas Diversos na Conta).
- Descrição: o que deve ser feito, em 1 a 4 frases objetivas.
- Tem anexo?: "Detalhamento." (a especificação em Word é sempre anexada).
"""

REGRAS_GERAIS = """
Regras:
- Escreva em português do Brasil, de forma objetiva, como um analista de sistemas.
- Baseie-se SOMENTE no que foi dito no vídeo e no que aparece nas telas. Não invente regras.
  Quando algo importante não estiver claro (valores limite, se vale para inclusão e alteração,
  permissões, parâmetros, mensagens), registre como pergunta em "perguntas", com uma sugestão
  de resposta provável.
- Nomes de telas, campos, botões e menus devem ser escritos exatamente como aparecem nas telas.
- "passos": descreva o caminho até o ponto da alteração, um passo por tela relevante, e associe
  a cada passo a melhor tela (figura). Use 3 a 6 figuras no total. Em cada figura:
  * "recorte": a região que interessa (normalmente a janela em uso, sem área de trabalho/barra de tarefas);
  * "destaques": 1 a 3 retângulos justos em volta do menu/botão/campo a que o passo se refere.
  As coordenadas são em pixels da tela original. Use a régua desenhada nas imagens da pasta
  telas_grade (linhas vermelhas = x, linhas azuis = y, a cada 100 px) para medir.
- "regras": regras de negócio numeradas RN01, RN02...
- "criterios": critérios de aceite no formato Dado/Quando/Então, numerados CA01, CA02...
  Cubra o caminho feliz, o bloqueio/erro e cancelamento quando fizer sentido.
- "casos_teste": casos de teste numerados CT01, CT02... com passos executáveis por um testador,
  resultado esperado verificável e a referência (CAxx, ou Pxx quando depender de uma pergunta).
  Inclua testes de limite e pelo menos um de regressão do que já funcionava.
- "perguntas": numeradas P01, P02... no máximo 8, só o que realmente muda a implementação ou os testes.
"""


def analise_inicial(nome: str, solicitante: str, transcricao: str, telas: list[dict]) -> str:
    lista = "\n".join(f"- telas_grade/{t['arquivo']} (instante {t['tempo']:.1f}s, {t['largura']}x{t['altura']} px)"
                      for t in telas)
    return f"""Você é analista de sistemas da TID Software. Um colaborador gravou um vídeo explicando
um serviço (alteração ou nova funcionalidade) no sistema SCI. Sua tarefa é entender o serviço
e preparar a especificação.

Nome dado ao serviço: {nome}
Solicitante informado: {solicitante or "[não informado]"}

Transcrição do áudio do vídeo (com tempos):
{transcricao}

Telas capturadas do vídeo, em ordem. Abra TODAS com a ferramenta Read antes de responder:
{lista}
{PADRAO_TID}
{REGRAS_GERAIS}
Nesta primeira análise, "decisoes" deve ser uma lista vazia.
Responda apenas com o JSON no formato pedido."""


def analise_final(analise: dict, respostas: list[dict], solicitante: str) -> str:
    resp = "\n".join(f"- {r['id']}: {r['pergunta']}\n  Resposta: {r['resposta']}" for r in respostas)
    return f"""Você é analista de sistemas da TID Software. Abaixo está a análise inicial de um
serviço e as respostas do solicitante para as perguntas que ficaram em aberto.

Atualize a análise incorporando as respostas:
- ajuste abertura, regras, critérios de aceite e casos de teste de acordo com cada resposta;
- casos de teste que dependiam de uma pergunta devem passar a ter resultado esperado definido
  e referência ao critério correspondente;
- registre cada pergunta e resposta em "decisoes" (texto da pergunta e resposta resumida);
- "perguntas" deve ficar vazia;
- mantenha as figuras (tela, recorte, destaques) como estão, a não ser que uma resposta mude o passo;
- solicitante: {solicitante or "[informar]"}.
Se uma resposta estiver vazia ou disser "não sei", mantenha o comportamento sugerido e
deixe isso claro na decisão.
{PADRAO_TID}

Análise inicial (JSON):
{json.dumps(analise, ensure_ascii=False, indent=1)}

Respostas:
{resp}

Responda apenas com o JSON atualizado no formato pedido."""
