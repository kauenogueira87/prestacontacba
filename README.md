# Presta Conta CBA

Site independente que mostra, só com dados oficiais da Câmara Municipal de Cuiabá, o que cada vereador apresentou desde janeiro de 2025: pedidos de melhoria nos bairros, perguntas e cobranças, homenagens, propostas de lei e outros. Tem busca por rua ou bairro e a lista de pedidos repetidos na mesma rua.

Não é um site da Câmara. Não dá nota, não compara e não recomenda ninguém.

## Como o robô funciona

A Câmara não aceita conexão dos servidores do GitHub, só de computadores comuns. Por isso o robô tem duas partes:

- **No computador** (`robo/rodar_no_pc.ps1`, agendado pelo `instalar_robo.ps1`): **na primeira vez do dia que você entra no Windows** (ou desbloqueia a tela), coleta os dados e envia o arquivo para a branch `coleta`, junto com o aviso (`aviso.yml`) que faz o GitHub publicar na hora.
- **No GitHub** (`.github/workflows/robo.yml`): assim que o computador avisa (e, de reserva, a cada 4 horas), valida a coleta nova, gera o site e publica.

Os passos:

1. **Coleta** (`robo/coletar.py`, no computador): busca na API pública e nas consultas do Processo Legislativo Eletrônico da Câmara a lista de vereadores, todas as propostas de cada um desde 01/01/2025 e as leis por ano. Quando existe uma coleta anterior, baixa só os últimos 45 dias e junta. Se a conta não fechar com o total da API, refaz aquele vereador inteiro.
2. **Validação** (`robo/validar.py`): só segue se tudo passar:
   - a coleta não teve erros;
   - o número de vereadores é normal (20 a 45 no total, 20 a 35 em exercício);
   - cada vereador tem todas as propostas que a API informa (folga de 3);
   - o total não caiu mais de 2% em relação à última versão boa;
   - nenhum vereador com 100 ou mais propostas perdeu mais de 5%;
   - pelo menos 95% das propostas têm data e texto;
   - a divisão em grupos não mudou mais de 10 pontos.
3. **Geração** (`robo/gerar.py`): classifica cada proposta com a regra de `robo/classificar.py`, acha rua, bairro e tipo de pedido com `robo/enderecos.py` e gera o site em `dist/`.
4. **Publicação**: envia para o GitHub Pages.
5. **Guarda** a coleta aprovada na release `estado`, que vira a base de comparação do dia seguinte.

**Se qualquer passo falhar, nada é publicado.** O site continua na última versão boa, a execução fica vermelha em Actions e o robô abre uma issue com o motivo. Se o computador não enviar coleta em 30 horas (por exemplo, um dia sem ligar), o **Vigia do robô** (`.github/workflows/vigia.yml`) abre uma issue às 09:17.

## Instalar no computador

1. Baixe o `instalar_robo.ps1` deste repositório.
2. Clique com o botão direito nele → **Executar com o PowerShell**.
3. Ele instala Git e Python se faltarem, baixa o código em `Downloads\prestacontacba`, agenda a tarefa **PrestaContaCBA** e roda uma vez. No primeiro envio, o GitHub pede login no navegador.

O robô roda uma vez por dia, 3 minutos depois que você entra no Windows, se houver internet. Se falhar, tenta de novo na próxima entrada. Os registros de cada execução ficam em `Downloads\prestacontacba\logs`.

## Rodar à mão

No computador: Agendador de Tarefas → **PrestaContaCBA** → Executar. A primeira coleta é completa e leva de 2 a 3 horas, porque o servidor da Câmara responde devagar. As seguintes buscam só os últimos 45 dias.

## Limites conhecidos

- A Câmara não publica, em formato aberto, a presença nem o voto de cada vereador.
- Os grupos, os endereços e os pedidos repetidos são uma classificação deste site, feita por regra de palavras. O site mostra o motivo de cada proposta estar onde está.
- O partido vem do cadastro da Câmara e pode estar desatualizado.
