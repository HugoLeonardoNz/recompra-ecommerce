select linha, nota, produto, descricao, quantidade, preco, valor, emitida_em, cliente, pais
from {{ ref('stg_linhas') }} where quarentena is null and quantidade > 0
