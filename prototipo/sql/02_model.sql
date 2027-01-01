INSERT INTO pulso_proto.dim_branch
SELECT branch_id::bigint, branch FROM pulso_proto_stage.branch;
INSERT INTO pulso_proto.dim_product
SELECT product_id::bigint, category, product, list_price_clp::bigint,
       base_unit_cost_clp::bigint, minimum_stock::bigint FROM pulso_proto_stage.product;
INSERT INTO pulso_proto.dim_channel
SELECT channel_id::bigint, channel FROM pulso_proto_stage.channel;
INSERT INTO pulso_proto.dim_date
SELECT sale_date::date, year::integer, month::integer, month_name,
       quarter::integer, weekday::integer FROM pulso_proto_stage.calendar;
INSERT INTO pulso_proto.fact_sale_line
SELECT sale_line_id::bigint, sale_date::date, branch_id::bigint, product_id::bigint,
       channel_id::bigint, quantity::bigint, unit_price_clp::bigint, unit_cost_clp::bigint,
       discount_clp::bigint, net_sales_clp::bigint, cost_clp::bigint
FROM pulso_proto_stage.sale_line;

-- Sum CLP before dividing. Include branches with no sales; their percentage is NULL.
CREATE VIEW pulso_proto.v_branch_metrics AS
WITH amounts AS (
    SELECT b.branch_id, b.branch, count(f.sale_line_id) AS line_count,
           coalesce(sum(f.quantity), 0) AS units,
           coalesce(sum(f.quantity * f.unit_price_clp), 0) AS gross_sales_clp,
           coalesce(sum(f.discount_clp), 0) AS discounts_clp,
           coalesce(sum(f.net_sales_clp), 0) AS net_sales_clp,
           coalesce(sum(f.cost_clp), 0) AS cost_clp
    FROM pulso_proto.dim_branch b
    LEFT JOIN pulso_proto.fact_sale_line f USING (branch_id)
    GROUP BY b.branch_id, b.branch
)
SELECT *, net_sales_clp - cost_clp AS gross_margin_clp,
       round(100.0 * (net_sales_clp - cost_clp) / nullif(net_sales_clp, 0), 6) AS margin_pct
FROM amounts;

CREATE VIEW pulso_proto.v_reconciliation AS
WITH reference AS (
    SELECT branch_id::bigint AS branch_id,
           sum(net_sales_clp::bigint) AS net_sales_clp,
           sum(cost_clp::bigint) AS cost_clp
    FROM pulso_proto_stage.reference_sales GROUP BY branch_id::bigint
)
SELECT coalesce(a.branch_id, r.branch_id) AS branch_id,
       coalesce(a.net_sales_clp, 0) - coalesce(r.net_sales_clp, 0) AS net_sales_clp_difference,
       coalesce(a.cost_clp, 0) - coalesce(r.cost_clp, 0) AS cost_clp_difference,
       coalesce(a.gross_margin_clp, 0) -
           (coalesce(r.net_sales_clp, 0) - coalesce(r.cost_clp, 0)) AS gross_margin_clp_difference
FROM pulso_proto.v_branch_metrics a FULL JOIN reference r USING (branch_id);
