---
name: DRO/P
description: Papel morno, tinta quase preta e uma linha fina. O dado é a única coisa que fala alto.
colors:
  mist: "oklch(0.945 0.004 85)"
  mist-raised: "oklch(0.96 0.003 85)"
  mist-sunken: "oklch(0.91 0.005 85)"
  hairline: "oklch(0.86 0.008 85)"
  ink: "oklch(0.22 0.01 85)"
  ink-soft: "oklch(0.42 0.01 85)"
  alert: "oklch(0.48 0.08 25)"
  charcoal: "oklch(0.24 0.008 260)"
  charcoal-raised: "oklch(0.27 0.008 260)"
  charcoal-sunken: "oklch(0.3 0.008 260)"
  hairline-dark: "oklch(0.36 0.01 260)"
  paper: "oklch(0.93 0.005 85)"
  paper-soft: "oklch(0.72 0.01 85)"
  alert-dark: "oklch(0.65 0.1 25)"
typography:
  display:
    fontFamily: "Bebas Neue, sans-serif"
    fontSize: "6rem"
    fontWeight: 400
    lineHeight: 1
    letterSpacing: "0.04em"
  headline:
    fontFamily: "Bebas Neue, sans-serif"
    fontSize: "2.25rem"
    fontWeight: 400
    letterSpacing: "0.025em"
  title:
    fontFamily: "IBM Plex Sans, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.375
  body:
    fontFamily: "IBM Plex Sans, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.43
  label:
    fontFamily: "IBM Plex Mono, monospace"
    fontSize: "0.625rem"
    fontWeight: 400
    letterSpacing: "0.1em"
rounded:
  lg: "0.15rem"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.mist}"
    typography: "{typography.body}"
  drop-zone:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "56px 24px"
  section-label:
    textColor: "{colors.ink-soft}"
    typography: "{typography.label}"
  grade-card:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.mist}"
    padding: "16px"
    width: "176px"
---

# Design System: DRO/P

## Overview

**Creative North Star: "A folha na mesa"**

O Drop parece uma folha de papel morno em cima de uma mesa: quase vazia, com uma marca grande no alto e um lugar para soltar o arquivo no meio. Nada disputa atenção com o dado.

O peso vem do contraste de tamanho, não de cor. Uma palavra enorme em Bebas convive com rótulos minúsculos em mono, e entre os dois há espaço vazio. As linhas são finas e retas, sem sombras.

**Key Characteristics:**

- Um tom só de papel e um de tinta, em claro e escuro
- Linhas de 1 px no lugar de caixas e sombras
- Linha tracejada quer dizer "lugar vazio, esperando algo"
- Poucas frases, cada uma dita uma vez

## Colors

Neutros mornos no claro, carvão levemente azulado no escuro. Cor só quando significa algo.

### Primary

- **Tinta** (`--foreground`, `--primary`): texto, marca, ícones e o botão principal. Também marca o que está protegido.

### Secondary

- **Alerta** (`--destructive`): dado pessoal exposto e erro. Um vermelho seco, sem brilho.

### Neutral

- **Névoa** (`--background`): o papel. Nunca branco puro na tela. No PDF vira branco, porque o papel já tem a própria cor.
- **Névoa elevada e rebaixada** (`--card`, `--muted`): estados e áreas de apoio.
- **Fio** (`--border`): todas as divisões.
- **Tinta suave** (`--muted-foreground`): texto de apoio e rótulos.

As cores `--chart-1` a `--chart-5` pertencem aos gráficos e não entram na interface.

### Named Rules

**A regra do vermelho.** Vermelho só aparece em dado pessoal exposto ou erro, sempre com ícone e texto juntos. Protegido não é verde: é tinta, com o sinal de verificado.

## Typography

**Display:** Bebas Neue, só maiúsculas, para a marca e a manchete.
**Body:** IBM Plex Sans, para tudo que se lê.
**Label/Mono:** IBM Plex Mono, para rótulos, nomes de coluna e contagens.

### Hierarchy

- **Display** (72 px, 96 px a partir de 768 px, altura 1, espaço 0,04em): a marca DRO/P.
- **Headline** (36 a 60 px): título de página e manchete do relatório.
- **Title** (20 px, peso 600): título de cada achado.
- **Body** (14 px na interface, 16 px no relatório, até 65 caracteres por linha): texto.
- **Label** (10 ou 11 px, maiúsculas, espaço 0,1em): rótulos curtos.

**A regra do rótulo.** O rótulo em mono nomeia uma seção ou acompanha um dado. Ele não fica em cima de outro título.

## Layout

- Página inicial em uma coluna de 672 px, com a margem. Relatório com 672 px de texto, a mesma largura de um A4 com margens de 16 mm: a tela e o papel quebram as linhas no mesmo lugar.
- Margem lateral de 20 px. Espaços entre partes de 32 px ou mais; dentro de um grupo, 8 a 12 px.
- No celular a estrutura muda (quatro colunas viram duas); o tamanho do texto de leitura não muda.

## Elevation & Depth

Não há sombras. A profundidade vem de uma linha de 1 px, de um fundo levemente mais escuro ou, nos diálogos, de um véu sobre a página.

## Shapes

Cantos quase retos (`--radius`, 0,15rem). A inclinação de 21,5° da barra do nome é a única diagonal do sistema.

- **Linha cheia:** separa.
- **Linha tracejada:** convida ou reserva lugar (área de soltar, gráfico que ainda não chegou).

## Components

### Área de soltar

Tracejada, sem fundo. Com o mouse em cima, a linha escurece. Com um arquivo por cima, a linha vira tinta, o fundo clareia e a área cresce 1%. A página inteira aceita o arquivo. Foco de teclado visível na própria área.

### Botões

- **Principal:** fundo tinta, texto papel, sem sombra.
- **Secundário:** borda tracejada na largura toda, texto suave que escurece com o mouse em cima.
- **Link de apoio:** rótulo em mono, maiúsculas.

### Linhas de lista

Separadas por um fio de 1 px, texto à esquerda e contagem em mono à direita.

### Coluna protegida (assinatura)

Uma coluna de planilha com nome, ícone e três valores. Exposta: vermelho, alerta e um tremor curto. Protegida: uma tarja passa por cima de cada valor e deixa o código no lugar, com o sinal de verificado.

### Índice do relatório

Uma linha que fica no alto enquanto a página rola: Resumo, Achados, Saúde dos dados e Próximos passos. São âncoras, não abas: o relatório é um documento só, e tudo vai para o PDF. A parte que está sendo lida fica em tinta, com um traço de 2 px embaixo. O índice se alinha ao texto, e as ações do relatório (compartilhar, salvar) ao cabeçalho. Em janela estreita as ações ganham uma linha própria, que sai com a rolagem. No celular cada parte mostra só a palavra principal. Não é impresso.

### Cartão da nota (assinatura)

O único bloco cheio de tinta na leitura: "Saúde dos dados", a nota de A a E em Bebas e uma frase com o motivo. Fica ao lado da manchete e leva à parte de saúde. Não muda de cor com a nota: a letra e a frase dizem tudo. No papel vira um contorno de 1 px, porque o navegador pode não imprimir fundos.

### Panorama

Números em Bebas de 36 px com o rótulo embaixo, e uma linha baixa do período, em tinta. O destaque marca só os pontos com número. Diz que conta todos os dados, porque o chat pode ter mudado o foco do resto.

### Linha de problema

Mensagem, barra, percentual e contagem. Todas as barras têm a mesma escala, escrita ao lado do primeiro grupo, e a menor ainda aparece. A barra é feita de bordas, para sair em qualquer impressão. A linha inteira abre a lista de onde está o problema ("Ver quais"), que não é impressa. O que passou leva o sinal de verificado; o que não deu para conferir, um círculo tracejado.

### Bloco do relatório

Fio no alto, título, texto, gráfico e a base de linhas usadas. Não quebra entre páginas no A4.

## Motion

A animação explica uma mudança ou não existe. São três momentos:

- **Abertura:** o cursor se inclina, vira a barra e solta as letras; a marca sobe até o lugar dela na página. É o próprio título que se move.
- **Proteção:** achar, tremer, passar a tarja, verificar.
- **Relatório:** os blocos entram em sequência, menos de um segundo no total.

Curva de chegada `cubic-bezier(0.16, 1, 0.3, 1)`. Com `prefers-reduced-motion`, nada se desloca: a abertura some e os outros dois trocam de estado no lugar.

## Do's and Don'ts

### Do:

- **Do** usar os tokens de `apps/web/app/globals.css`, que já trocam entre claro e escuro.
- **Do** juntar ícone e texto a toda cor com significado.
- **Do** deixar o espaço vazio. Se a tela parece cheia, falta tirar algo.

### Don't:

- **Don't** usar sombra, degradê, brilho ou cartões dentro de cartões.
- **Don't** usar `text-red-700` ou outra cor fixa: ela não muda no escuro. Use `text-destructive`.
- **Don't** usar Bebas em texto corrido, botões ou rótulos.
- **Don't** abrir diálogo para algo que cabe no lugar.
