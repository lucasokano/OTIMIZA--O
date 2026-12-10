# IOAD — Formato das Instâncias

Este diretório contém as instâncias do problema **O Escritório Imperial de
Documentos Autênticos (IOAD)**.

## Primeira linha

```text
n m q B
```

- `n`: número de escritórios, identificados de `1` a `n`;
- `m`: número de permissões de autenticação;
- `q`: identificador do Arquivo Imperial, que guarda o documento original;
- `B`: orçamento total disponível para instalar prensas encantadas.

## Permissões

As `m` linhas seguintes têm o formato:

```text
i j c c_reduzido b
```

Cada linha descreve uma permissão específica:

- `i`: escritório autorizado a produzir a cópia autenticada;
- `j`: escritório que recebe a cópia;
- `c`: custo administrativo de usar a permissão sem uma prensa;
- `c_reduzido`: custo administrativo de usar a permissão após a instalação de
  sua prensa encantada;
- `b`: parcela do orçamento consumida pela instalação dessa prensa.

Todas as quantidades são inteiras. A ordem das linhas identifica as permissões:
a primeira permissão tem número 1, a segunda tem número 2, e assim por diante.
Cada prensa é específica para a permissão apresentada em sua linha.
