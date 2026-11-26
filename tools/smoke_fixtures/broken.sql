select * from {{ ref('stg_orders') }} where no_such_column = 1
