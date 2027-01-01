(TableName as text) as table =>
let
    Folder = Text.TrimEnd(pDataFolder, {"\", "/"}),
    Schema = Json.Document(File.Contents(Folder & "/schema.json")),
    Definition =
        if Schema[version] <> 1 then error "Unsupported schema version"
        else if not Record.HasFields(Schema[tables], TableName) then error "Unknown model table"
        else Record.Field(Schema[tables], TableName),
    FileName =
        if Definition[file] <> (TableName & ".csv") then error "Unexpected CSV filename"
        else Definition[file],
    Expected = List.Transform(Definition[columns], each [name]),
    Raw = Csv.Document(
        File.Contents(Folder & "/" & FileName),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Raw, [PromoteAllScalars = true]),
    Checked =
        if Table.ColumnNames(Headers) <> Expected then error "CSV columns differ from schema"
        else Headers,
    TypeFor = (Kind as text) as type =>
        if Kind = "int64" then Int64.Type
        else if Kind = "date" then type date
        else if Kind = "text" then type text
        else error "Unsupported column type",
    DateColumns = List.Select(Definition[columns], each [type] = "date"),
    IsoDates = Table.TransformColumns(
        Checked,
        List.Transform(DateColumns, each {[name],
            (Value as text) as date => Date.FromText(Value, [Format = "yyyy-MM-dd", Culture = "en-US"]),
            type date})
    ),
    // Parse dates explicitly; use the shared type map for every other field.
    OtherColumns = List.Select(Definition[columns], each [type] <> "date"),
    OtherTypes = List.Transform(OtherColumns, each {[name], TypeFor([type])}),
    Converted = Table.TransformColumnTypes(IsoDates, OtherTypes, "en-US"),
    Errors = Table.SelectRowsWithErrors(Converted),
    Nulls = Table.SelectRows(Converted, each List.Contains(Record.FieldValues(_), null)),
    Result =
        if not Table.IsEmpty(Errors) then error "CSV contains type conversion errors"
        else if not Table.IsEmpty(Nulls) then error "CSV contains missing values"
        else Converted
in
    Result
