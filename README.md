# Kendrick

Assistente pessoal de compras no Telegram. Organize sua lista e despensa,
acompanhe o que está acabando e planeje reposições — com confirmações antes de
alterar a lista.

## Comece aqui

### 1. Prepare o bot no Telegram

1. Crie um bot com o [@BotFather](https://t.me/BotFather) e copie o token.
2. Descubra seu ID numérico do Telegram. Somente os IDs configurados poderão
   usar o Kendrick.

### 2. Configure e inicie

No Windows, dê duplo clique em `iniciar-kendrick.bat`. Na primeira execução,
ele prepara o ambiente e cria o arquivo `.env` a partir do exemplo. Preencha
nele o token e seu ID:

```dotenv
TELEGRAM_BOT_TOKEN=seu_token
TELEGRAM_ALLOWED_USER_IDS=123456789
```

Salve o arquivo e execute `iniciar-kendrick.bat` novamente. Quando o bot
conectar, abra a conversa no Telegram e envie `/start`.

Para autorizar mais pessoas, separe os IDs por vírgula. Não compartilhe o
token: ele permite controlar o bot.

## Console e comandos

Depois de enviar `/boot` (ou o atalho padrão `/start`), use o menu persistente.
O Kendrick também aceita somente estes três comandos no menu do Telegram:

| Comando | O que faz |
|---|---|
| `/boot` | Inicia o Kendrick. O `/start` padrão do Telegram continua como atalho. |
| `/console` | Abre o menu principal. |
| `/help` | Mostra as instruções. |

O console mostra três áreas: **Lista**, **Estoque** e **Logs**. As telas de
Lista e Estoque apresentam botões contextuais para adicionar itens, registrar
compras, atualizar quantidades ou remover produtos. Também é possível enviar
diretamente o nome de um item; o Kendrick pede a quantidade e o adiciona à
lista. Para interromper uma etapa, abra `/console`.

## Operações disponíveis

Use `/console` para voltar ao menu sempre que precisar. O registro de uma
compra remove a quantidade correspondente da lista e alimenta o histórico.
Quantidades decimais aceitam vírgula ou ponto. Atualizar o estoque e registrar
uma compra são operações independentes.

Os fluxos de consumo diário, previsão de reposição, prioridades e sugestões
com IA foram removidos para manter a operação direta.

## Dados e privacidade

- O bot aceita apenas mensagens privadas de usuários listados em
  `TELEGRAM_ALLOWED_USER_IDS`.
- A lista, a despensa e o histórico são guardados localmente em
  `kendrick.sqlite3`, separados por usuário.
- Análises e confirmações pendentes ficam na memória e são perdidas quando o
  processo é reiniciado.
- O arquivo `.env` contém o token e não deve ser compartilhado. Ele é ignorado
  pelo Git.

## Testes e execução pelo terminal

Com o Python 3.10 ou superior instalado, abra o PowerShell na pasta do projeto.
O atalho é a forma mais simples de iniciar; se preferir, use:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m kendrick_bot
```

`requirements.txt` contém as dependências para executar o bot; `requirements-dev.txt`
inclui também as ferramentas de teste.
