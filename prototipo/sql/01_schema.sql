-- Disposable prototype only: fail if either schema already exists. No DROP/TRUNCATE.
CREATE SCHEMA pulso_proto_stage;
CREATE SCHEMA pulso_proto;

CREATE TABLE pulso_proto_stage.branch (branch_id text, branch text);
CREATE TABLE pulso_proto_stage.product (
    product_id text, category text, product text, list_price_clp text,
    base_unit_cost_clp text, minimum_stock text
);
CREATE TABLE pulso_proto_stage.channel (channel_id text, channel text);
CREATE TABLE pulso_proto_stage.calendar (
    sale_date text, year text, month text, month_name text, quarter text, weekday text
);
CREATE TABLE pulso_proto_stage.sale_line (
    sale_line_id text, sale_date text, branch_id text, product_id text, channel_id text,
    quantity text, unit_price_clp text, unit_cost_clp text, discount_clp text,
    net_sales_clp text, cost_clp text
);
CREATE TABLE pulso_proto_stage.reference_sales (
    month text, branch_id text, category text, channel_id text,
    net_sales_clp text, cost_clp text, units text, discounts_clp text, line_count text
);

CREATE TABLE pulso_proto.dim_branch (
    branch_id bigint PRIMARY KEY CHECK (branch_id > 0),
    branch text NOT NULL CHECK (length(trim(branch)) > 0)
);
CREATE TABLE pulso_proto.dim_product (
    product_id bigint PRIMARY KEY CHECK (product_id > 0),
    category text NOT NULL CHECK (length(trim(category)) > 0),
    product text NOT NULL CHECK (length(trim(product)) > 0),
    list_price_clp bigint NOT NULL CHECK (list_price_clp >= 0),
    base_unit_cost_clp bigint NOT NULL CHECK (base_unit_cost_clp >= 0),
    minimum_stock bigint NOT NULL CHECK (minimum_stock >= 0)
);
CREATE TABLE pulso_proto.dim_channel (
    channel_id bigint PRIMARY KEY CHECK (channel_id > 0),
    channel text NOT NULL CHECK (length(trim(channel)) > 0)
);
CREATE TABLE pulso_proto.dim_date (
    sale_date date PRIMARY KEY,
    year integer NOT NULL CHECK (year = extract(year FROM sale_date)),
    month integer NOT NULL CHECK (month = extract(month FROM sale_date)),
    month_name text NOT NULL CHECK (length(trim(month_name)) > 0),
    quarter integer NOT NULL CHECK (quarter = extract(quarter FROM sale_date)),
    weekday integer NOT NULL CHECK (weekday = extract(isodow FROM sale_date))
);
CREATE TABLE pulso_proto.fact_sale_line (
    sale_line_id bigint PRIMARY KEY CHECK (sale_line_id > 0),
    sale_date date NOT NULL REFERENCES pulso_proto.dim_date,
    branch_id bigint NOT NULL REFERENCES pulso_proto.dim_branch,
    product_id bigint NOT NULL REFERENCES pulso_proto.dim_product,
    channel_id bigint NOT NULL REFERENCES pulso_proto.dim_channel,
    quantity bigint NOT NULL CHECK (quantity > 0),
    unit_price_clp bigint NOT NULL CHECK (unit_price_clp >= 0),
    unit_cost_clp bigint NOT NULL CHECK (unit_cost_clp >= 0),
    discount_clp bigint NOT NULL CHECK (discount_clp BETWEEN 0 AND quantity * unit_price_clp),
    net_sales_clp bigint NOT NULL CHECK (net_sales_clp = quantity * unit_price_clp - discount_clp),
    cost_clp bigint NOT NULL CHECK (cost_clp = quantity * unit_cost_clp)
);
