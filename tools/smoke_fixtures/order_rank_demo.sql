-- deliberately order-dependent positive control: tie-prone ROW_NUMBER (ties on order_date)
select order_id, customer_id, order_date,
       row_number() over (partition by order_date) as rn_within_day
from {{ ref('stg_orders') }}
