# Data dictionary and OTIF gaps

## Implemented source-to-model mapping

All records are synthetic. Original names are retained below for traceability; the SQL model uses English names. Dimension relationships are one-to-many toward the sale-line fact. Prices and costs in the sale line are the historical values for this prototype; dimension list prices/base costs do not replace them.

| Source / row count | Grain and fields | PostgreSQL target |
| --- | --- | --- |
| `DimSucursal.csv` / 4 | One branch; `SucursalID` unique positive key, `Sucursal` populated label | `pulso_proto.dim_branch` |
| `DimProducto.csv` / 60 | One SKU; `ProductoID`, `Categoria`, `Producto`, `PrecioListaCLP`, `CostoUnitarioBaseCLP`, `StockMinimo`; labels populated, amounts nonnegative | `pulso_proto.dim_product` |
| `DimCanal.csv` / 3 | One channel; `CanalID`, `Canal`; Tienda, Web, Retiro in the supplied data | `pulso_proto.dim_channel` |
| `DimFecha.csv` / 365 | One date in 2026; `Fecha`, `Ano`, `Mes`, `MesNombre`, `Trimestre`, `DiaSemana`; numeric attributes must agree with the date; weekday Monday=1 | `pulso_proto.dim_date` |
| `FactVenta.csv` / 20,675 | One sale line; `VentaLineaID` unique positive key, `Fecha`, `SucursalID`, `ProductoID`, `CanalID`, `Cantidad`, `PrecioUnitarioCLP`, `CostoUnitarioCLP`, `DescuentoCLP`, `VentaNetaCLP`, `CostoTotalCLP` | `pulso_proto.fact_sale_line` |
| `resumen.json` / 862 sales groups | `sales`: arrays of `[month, branch_id, category, channel_id, net_sales, cost, units, discounts, line_count]`; `totals`: global controls; `branches`: labels and IDs | `pulso_proto_stage.reference_sales` for sales groups; Python validates global controls and branch labels |

All monetary source fields are nonnegative integers measured in CLP, excluding simulated taxes. Discount is a line amount, not a per-unit amount or percentage. Fact foreign keys are required; missing dimensions stop processing. Empty sales datasets are rejected by this prototype, while individual branches without sales are supported. `VentaLineaID` identifies a line and cannot be interpreted as a transaction, order or customer ID. Month in the reference cube has no year, so multiple calendar years are rejected; revise its grain before introducing multiple years.

## Output metrics

| Metric | Definition / behavior |
| --- | --- |
| `line_count` | Count sale lines; never claim this counts tickets or orders |
| `units` | Sum `Cantidad` |
| `gross_sales_clp` | Sum `Cantidad * PrecioUnitarioCLP` |
| `discounts_clp` | Sum `DescuentoCLP` |
| `net_sales_clp` | Sum `VentaNetaCLP` after per-line formula validation |
| `cost_clp` | Sum `CostoTotalCLP` after per-line formula validation |
| `gross_margin_clp` | Net sales minus cost; may be negative |
| `margin_pct` | 100 × total gross margin / total net sales; six decimals; NULL if net sales is zero |
| `*_difference` | CSV metric minus summary control by branch; must equal zero |

## Present but outside this implementation

The existing ZIP also contains `FactInventarioMensual.csv` (2,880 month-end × branch × SKU snapshots) and `FactMetaMensual.csv` (48 month-end × branch targets). This delivery does not load, validate or reconcile them. Their stated counts and restrictions come from the supplied dataset, not from an implemented inventory or performance model.

- Inventory fields are `Fecha`, `SucursalID`, `ProductoID`, `StockUnidades`, `StockMinimo`, `ValorStockCLP`. These snapshots are not a movement ledger. Select a reporting cutoff; do not sum stock across months. No channel grain exists. Receipts, transfers, adjustments, reservations and opening balances are absent, so stock cannot be reconciled to sales movements.
- Target fields are `Fecha`, `SucursalID`, `MetaVentaCLP`. Aggregate sales to month × branch before comparing. Do not join monthly targets directly to sale lines or distribute them to SKU/category/channel without an agreed allocation rule. A future report should hide target attainment when product/category/channel filters make the denominator incomparable, or require an explicit business rule.
- The dataset contains no accounts receivable/payable, payments, maturities or opening cash. Revenue and gross margin cannot be presented as cash flow.

## Why OTIF cannot be calculated

OTIF requires a defined order population, promised service and evidence of fulfilled quantities on time. A sale date, channel label or stock snapshot supplies none of these. No numerator, denominator, percentage or proxy is delivered.

| Missing input | Minimum information to agree before generating new synthetic data |
| --- | --- |
| Order header | Stable order ID, creation timestamp, responsible branch, customer/service segment, lifecycle status |
| Order lines | Stable order-line ID, SKU, ordered quantity and unit of measure |
| Promise | Promised timestamp/window, time zone, original and revised promise history, rule for permitted revisions |
| Fulfillment events | Order-line linkage, delivered/accepted quantity and timestamp, event ID for deduplication, split shipments |
| Exceptions | Cancellation time/reason, substitutions, backorders, refused deliveries and returns, with eligibility rules |
| Observation cutoff | As-of timestamp, treatment of open and overdue orders, period assignment and late-arriving events |

A possible definition to validate is: an eligible order passes only when every eligible line has its full accepted quantity delivered within the agreed promise. OTIF would then be passing orders divided by eligible orders, with NULL for an empty population. This is a proposal, not a confirmed rule. Order versus line grain, due-period versus created-period denominator, tolerance windows, cancellation exclusions and promise revisions all need Javier's decision. Subscriptions would require a different fulfillment/service obligation definition.

Before an OTIF milestone is accepted, add fixtures for exact-deadline delivery, partial/on-time then late completion, overdue open orders, permitted and forbidden cancellations, duplicate delivery events, revised promises, zero eligible orders and cross-time-zone boundaries. Check order-level outcomes and the denominator separately. These tests are future requirements; none is claimed as implemented here.
