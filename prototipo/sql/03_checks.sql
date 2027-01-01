-- These assertions raise an exception and roll back the enclosing transaction on failure.
DO $$
BEGIN
    IF (SELECT count(DISTINCT year) FROM pulso_proto.dim_date) <> 1
    THEN RAISE EXCEPTION 'Reference grain supports a single calendar year'; END IF;

    IF EXISTS (
        SELECT 1 FROM pulso_proto_stage.reference_sales
        GROUP BY month::integer, branch_id::bigint, category, channel_id::bigint HAVING count(*) > 1
    ) THEN RAISE EXCEPTION 'Duplicate reference grain'; END IF;

    IF EXISTS (
        WITH actual AS (
            SELECT d.month, f.branch_id, p.category, f.channel_id,
                   sum(f.net_sales_clp) AS net_sales_clp, sum(f.cost_clp) AS cost_clp,
                   sum(f.quantity) AS units, sum(f.discount_clp) AS discounts_clp, count(*) AS line_count
            FROM pulso_proto.fact_sale_line f
            JOIN pulso_proto.dim_date d USING (sale_date)
            JOIN pulso_proto.dim_product p USING (product_id)
            GROUP BY d.month, f.branch_id, p.category, f.channel_id
        ), reference AS (
            SELECT month::integer AS month, branch_id::bigint AS branch_id, category,
                   channel_id::bigint AS channel_id, net_sales_clp::bigint AS net_sales_clp,
                   cost_clp::bigint AS cost_clp, units::bigint AS units,
                   discounts_clp::bigint AS discounts_clp, line_count::bigint AS line_count
            FROM pulso_proto_stage.reference_sales
        )
        SELECT 1 FROM actual a FULL JOIN reference r USING (month, branch_id, category, channel_id)
        WHERE ROW(a.net_sales_clp, a.cost_clp, a.units, a.discounts_clp, a.line_count)
              IS DISTINCT FROM ROW(r.net_sales_clp, r.cost_clp, r.units, r.discounts_clp, r.line_count)
    ) THEN RAISE EXCEPTION 'CSV/summary grain mismatch'; END IF;

    IF EXISTS (
        SELECT 1 FROM pulso_proto.v_reconciliation
        WHERE net_sales_clp_difference <> 0 OR cost_clp_difference <> 0 OR gross_margin_clp_difference <> 0
    ) THEN RAISE EXCEPTION 'Branch reconciliation mismatch'; END IF;

    IF (SELECT count(*) FROM pulso_proto.fact_sale_line) <>
       (SELECT count(*) FROM pulso_proto_stage.sale_line)
    THEN RAISE EXCEPTION 'Stage/model row count mismatch'; END IF;

    IF (SELECT sum(net_sales_clp) FROM pulso_proto.v_branch_metrics) IS DISTINCT FROM
       (SELECT sum(net_sales_clp::bigint) FROM pulso_proto_stage.sale_line)
    THEN RAISE EXCEPTION 'Stage/branch net sales mismatch'; END IF;
END $$;

-- Reference queries, also suitable for a future Power Query connection.
SELECT * FROM pulso_proto.v_branch_metrics ORDER BY branch_id;
SELECT * FROM pulso_proto.v_reconciliation ORDER BY branch_id;
SELECT sum(net_sales_clp) AS net_sales_clp, sum(cost_clp) AS cost_clp,
       sum(gross_margin_clp) AS gross_margin_clp,
       round(100.0 * sum(gross_margin_clp) / nullif(sum(net_sales_clp), 0), 6) AS margin_pct
FROM pulso_proto.v_branch_metrics;
