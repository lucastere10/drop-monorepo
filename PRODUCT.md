# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Recrutadores e pessoas da área**, que abrem o Drop por um minuto para avaliar a engenharia. Precisam sair dizendo: "é aquele que protege os dados e escreve o relatório".
- **Quem tem planilhas e precisa apresentar algo** para a diretoria, sem tempo ou sem prática de análise.

## Product Purpose

O Drop transforma planilhas em um relatório executivo com gráficos relevantes, e mascara os dados pessoais antes de qualquer envio.

É uma peça de portfólio. Não precisa ser comercial, mas precisa entregar benefício real.

## Positioning

Seus dados viram um relatório pronto para a diretoria. Os nomes que o Drop reconhece ficam no seu computador.

Em um chat de IA, o arquivo é enviado como está e a resposta se perde na conversa. No Drop, os dados chegam mascarados e o resultado é um documento para guardar e compartilhar.

## Operating Context

1. **Soltar:** CSV, Excel ou JSON abrem no navegador.
2. **Proteger:** as colunas com dados pessoais são mascaradas, à vista da pessoa.
3. **Ler:** um documento só, com índice:
   - **Resumo:** manchete, nota dos dados, o que dá para confiar e o que conferir antes.
   - **Panorama:** os números principais e um gráfico do período.
   - **Achados:** 3 a 5, cada um com seu gráfico.
   - **Saúde dos dados:** o que foi conferido, o que passou, o que falhou e em quais linhas.
   - **Próximos passos.**
4. **Entregar:** PDF ou link.

O relatório é lido na tela e em papel A4.

## Capabilities and Constraints

- **O envio só manda dados mascarados.** Os nomes reais ficam no IndexedDB do navegador de quem enviou, e voltam só para a tela e o PDF dessa pessoa.
- **Sem conta dá para fazer tudo**, inclusive conversar: 10 perguntas por relatório, que dura 24 horas. A conta serve para guardar e continuar.
- O código calcula todos os números. A IA escolhe os achados e escreve o texto, mas não digita números.
- **A nota dos dados, de A a E, vem do código e segue o pior problema**, nunca uma média: 37 pedidos sem pagamento em 4.000 ainda são 99% certos. Uma verificação que não pôde ser feita aparece no relatório e impede o A.
- Gráfico não tem área própria: aparece no panorama, nos achados e na saúde dos dados.
- O link público não mostra em quais linhas estão os problemas.
- Dizer **"os nomes que o Drop reconhece"**, nunca "os nomes" ou "todos os nomes": a máscara ainda deixa passar alguns, como um primeiro nome raro em uma coluna de título desconhecido.
- Dizer **"mascarado"**, nunca "anonimizado": dá para recuperar os nomes, então a LGPD ainda trata os dados como pessoais.
- Termos: achado, saúde dos dados, próximo passo, exemplo. Não usar "sample", "insight" ou "dataset" em telas novas.
- Os formatos trocados entre as partes estão em `contracts/`.

## Brand Commitments

- Nome e marca: **DRO/P**. A barra faz parte do nome.
- O drop no centro, poucas frases, muito espaço vazio.
- Sem telas de confirmação: a proteção aparece como uma animação curta.
- Português do Brasil, frases simples.

## Evidence on Hand

- Loja fictícia Vaga-lume: `apps/web/public/samples/vaga-lume`, com gabarito em `examples/vaga-lume/truth.json`.
- Relatório de exemplo: `contracts/examples/report.json`.
- Resultados medidos: página `/resultados`, gravada por `examples/measure.py`. Nunca editar os números à mão, e manter a seção do que eles não mostram.
- Não existem clientes, depoimentos nem números de uso. Não inventar.

## Product Principles

- **Mostrar, não prometer:** a pessoa vê a proteção acontecer nas colunas dela.
- **Só o que é verdade hoje:** uma frase entra na tela quando o código já cumpre.
- **O documento é o produto:** o que aparece na tela é o que sai no PDF.
- **Menos telas:** se dá para resolver no lugar, não abre outra página.

## Accessibility & Inclusion

- Cor nunca é o único sinal: sempre junto de ícone e texto.
- Toda animação respeita `prefers-reduced-motion`.
- Contraste mínimo de 4,5:1 no texto.
