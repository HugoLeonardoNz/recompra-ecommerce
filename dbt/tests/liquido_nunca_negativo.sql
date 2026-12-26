select * from {{ ref('int_compras') }} where liquido < -0.01
