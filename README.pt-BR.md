# HarnessLab

[English](README.md)

O HarnessLab é um kit experimental local de linha de comando para documentar chicotes elétricos automotivos fictícios. Ele valida a estrutura e as referências do JSON e gera um diagrama SVG rotulado, um PDF e uma tabela de pinos. O exemplo incluído traz o aviso **SYNTHETIC DEMONSTRATION — NOT FOR VEHICLE USE** (demonstração sintética, imprópria para uso em veículos).

O HarnessLab verifica somente a estrutura da documentação. Não simula eletricidade nem valida corrente, tensão, bitola, proteção de circuitos, compatibilidade física de componentes ou instalação em veículos. Não é uma ferramenta certificada de engenharia automotiva e não foi validado em veículo real.

## Prévia sintética

Esta prévia foi gerada a partir do exemplo fictício de dois módulos deste repositório.

[![Diagrama sintético de chicote HarnessLab](examples/generated/synthetic-demo.svg)](examples/generated/synthetic-demo.svg)

## Início rápido

Use Python 3.12 ou superior. Execute os comandos a seguir na pasta do repositório, com um ambiente Python ativo.

```sh
python -m pip install -r requirements.txt
python -m harnesslab validate examples/synthetic-demo.json
python -m harnesslab generate examples/synthetic-demo.json --out-dir generated
python -m unittest discover -s tests -v
```

A instalação pode baixar pacotes Python. Após a instalação, a validação e a geração ocorrem localmente. Coloque entre aspas os caminhos que contêm espaços. Quando a entrada é inválida, o comando informa o caminho do arquivo e o campo ou a posição do erro no JSON. A geração verifica a entrada antes de gravar `diagram.svg`, `diagram.pdf` e `pin-table.csv` na pasta indicada. Uma nova execução bem-sucedida substitui esses arquivos. Execuções simultâneas na mesma conta coordenam as atualizações. Em sistemas POSIX, a pasta de saída mantém o arquivo `.harnesslab.lock`, cujas permissões seguem a umask do processo. Mantenha o arquivo enquanto houver possibilidade de execuções simultâneas. No Windows, o bloqueio vale dentro de uma única sessão de logon e não cria arquivo. Gravações concorrentes de contas diferentes ou de sessões diferentes do Windows não são suportadas.

Veja o exemplo em [SVG](examples/generated/synthetic-demo.svg), [PDF](examples/generated/synthetic-demo.pdf) ou [CSV](examples/generated/synthetic-demo.csv). Os diagramas ocupam uma única página A3 em paisagem. Quando a escala do layout fica abaixo de 0,70, a CLI avisa que os rótulos podem ficar difíceis de ler; rótulos longos também podem ser reduzidos para caber. O PDF usa a fonte Helvetica interna e exibe caracteres sem glifo correspondente no formato `[U+XXXX]`, com mais dígitos hexadecimais acima de `U+FFFF`. Com `SOURCE_DATE_EPOCH` ausente ou em branco, o PDF usa uma data e hora fixas. Um timestamp Unix inteiro válido em `SOURCE_DATE_EPOCH` altera os metadados e os bytes do PDF. Um valor inválido interrompe a geração com uma mensagem de erro. O SVG e o CSV preservam o texto UTF-8. O CSV acrescenta um apóstrofo antes de campos que poderiam ser interpretados como fórmulas por planilhas.

As categorias específicas de uma rede e de seus pinos conectados devem ser iguais, a menos que a entrada JSON contenha uma explicação não vazia em `category_exception`. A CLI informa as exceções documentadas. As categorias `generic` e `unknown` são aceitas sem serem reescritas e geram um diagnóstico de categoria indeterminada. Essas regras verificam consistência de dados, não a parte elétrica. As cores distinguem categorias e não especificam as cores físicas dos fios. O HarnessLab desenha apenas as conexões declaradas na entrada.

- [Formato de dados JSON](docs/DATA_FORMAT.md)
- [Arquitetura](docs/ARCHITECTURE.md)
- [Proveniência e licenças das dependências](docs/PROVENANCE_AND_LICENSE.md)

O código-fonte, os testes do projeto, a documentação e o exemplo sintético são distribuídos sob a [Licença MIT](LICENSE). Os materiais históricos do PAVI Wiring, identificadores históricos de pinos e dados reais de veículos permanecem privados e não estão incluídos. Esta versão é uma nova implementação inspirada no projeto histórico PAVI Wiring, não a recuperação completa de seu gerador original. Parte do desenvolvimento teve auxílio de IA generativa; o código e os arquivos gerados foram revisados e testados para esta versão.

## Histórico do projeto

- **Publicação:** repositório criado em 2026-12-01.
- **Linha de origem:** As datas originais de desenvolvimento não foram verificadas; a data de criação do repositório é a única data verificada.
- **Último push verificado:** 2026-12-01. Estado: experimental.
- **Desenvolvimento e uso de IA:** A maior parte do código foi gerada com assistentes de IA (incluindo Codex, ChatGPT e Claude) sob a direção do autor; algumas partes foram escritas pelo autor. Não se reivindica autoria linha a linha. Contribuição do autor: requisitos, direção técnica, conhecimento do domínio, testes, avaliação de qualidade, integração e decisões.
