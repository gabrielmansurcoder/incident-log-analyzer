# Analisador de logs de incidente (incident-log-analyzer)

Ferramenta em Python que lê um arquivo de log em texto, classifica
os eventos por nível (erro, aviso e info), conta as ocorrências e
gera um resumo em Markdown para anexar à documentação de um
incidente.

> **Projeto de estudo.** Este repositório foi criado para estudo e
> laboratório. O log de exemplo incluído é totalmente fictício, com
> nomes e endereços reservados para documentação.

## O problema

Depois de um incidente, registrar o que aconteceu costuma depender
de ler o log inteiro e contar os eventos na mão. Isso é lento e
sujeito a erro, justamente na hora de fechar a documentação. Esta
ferramenta faz a parte mecânica: período coberto pelo arquivo,
quantidade de erros, avisos e informações, componentes mais citados,
distribuição por hora, mensagens mais frequentes e os primeiros
erros registrados. A análise da causa continua sendo trabalho de
quem acompanhou o atendimento.

## Requisitos

- Python 3.10 ou mais recente.
- Nenhuma biblioteca externa: só a biblioteca padrão.

## Formato do log

Uma linha por evento, neste formato (o componente entre colchetes é
opcional):

```text
2026-01-15 08:30:12 [INFO] [servico-exemplo] Serviço de exemplo iniciado
2026-01-15 08:42:18 [WARNING] [rede] Latência alta na resposta de 192.0.2.10
2026-01-15 08:52:40 [ERROR] [rede] Falha ao conectar em 192.0.2.10 na porta 443
```

Também é aceito o separador `T` entre data e hora
(`2026-01-15T08:52:40`). Os níveis reconhecidos são `ERROR`,
`CRITICAL` e `FATAL` (erro); `WARNING` e `WARN` (aviso); `INFO` e
`DEBUG` (info). Qualquer outro nível entra na classificação "outro".
Linhas fora do formato não interrompem a leitura: são contadas como
não reconhecidas e informadas no resumo.

## Uso

Gerar o resumo na tela, usando o log fictício de exemplo:

```bash
python log_analyzer.py examples/incident-example.log
```

Gravar o resumo em um arquivo Markdown:

```bash
python log_analyzer.py examples/incident-example.log -o resumo.md
```

Obter apenas os números, em JSON:

```bash
python log_analyzer.py examples/incident-example.log --json
```

A opção `--top` muda a quantidade de mensagens mais frequentes
listadas (padrão: 5).

## Códigos de saída

| Código | Significado |
| ---: | --- |
| 0 | Resumo gerado. |
| 1 | Arquivo não encontrado, ilegível ou sem nenhuma linha reconhecida. |
| 2 | Erro de uso ou de validação dos argumentos. |

## Testes

```bash
python -m unittest discover -s tests -v
```

## Limites

- A ferramenta reconhece um único formato de linha, descrito acima.
  Logs em outros formatos precisam ser convertidos antes, ou o
  formato precisa ser acrescentado ao código.
- As mensagens mais frequentes são contadas pelo texto exato. Duas
  mensagens iguais a menos de um número ou endereço contam como
  mensagens diferentes.
- O resumo descreve o que está no arquivo; ele não identifica a
  causa do incidente nem substitui o registro manual das ações
  tomadas.
- Arquivos muito grandes são lidos inteiros para a memória. Para o
  tamanho de log de um atendimento comum isso não é problema, mas
  não é a ferramenta indicada para arquivos de vários gigabytes.

## Licença

MIT. Veja o arquivo [LICENSE](LICENSE).
