# Snowflake BTS Data Ingestion — Beginner's Guide

## 1. What are we building?

This exercise loads Bureau of Transportation Statistics (BTS) flight data from files stored in Amazon S3 into a Snowflake table.

The workflow is:

1. Inspect the files in the S3 stage.
2. Set the Snowflake role, warehouse, and schema.
3. Define how Snowflake should read the CSV files.
4. Inspect the files to infer their column structure.
5. Create a raw table from that structure.
6. Load the actual records into the table.
7. Validate the load.

### High-level architecture

```text
Amazon S3
   |
   | BTS CSV files
   v
Snowflake external stage
FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/
   |
   | File format tells Snowflake how to read the files
   v
Schema inference
INFER_SCHEMA()
   |
   | Generates column definitions
   v
Raw Snowflake table
FLIGHTOPS.DEV_ISHITA.BTS_ONTIME_RAW
   |
   | COPY INTO loads the records
   v
Data available for SQL queries
```

**Important distinction:** An external stage is a reference to files in external storage. Creating or using the stage does not, by itself, copy those files into a Snowflake table. `COPY INTO` performs the actual load.

---

## 2. Inspect the files with `LIST`

```sql
LIST @FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/;
```

`LIST` displays files available at a stage location. The output includes details such as file names, sizes, and last-modified information.

Breakdown:

| Part | Meaning |
|---|---|
| `LIST` | List files available at a stage location |
| `@` | Identifies a Snowflake stage reference |
| `FLIGHTOPS` | Database |
| `BRONZE` | Schema |
| `S3_BRONZE_STAGE` | Stage name |
| `/bts/` | Folder or path within the stage |

For example, the stage might contain:

```text
bts/
  2023.csv
  2024.csv
  2025.csv
```

The names above are illustrative; `LIST` shows the files actually available to your stage.

### New concept: stage

A **stage** is a Snowflake object that identifies a location where data files are stored or made available for loading and unloading.

An **external stage** points to an external storage location, such as Amazon S3. The files remain in S3 until a load operation reads them into Snowflake.

---

## 3. Set your Snowflake working context

```sql
USE ROLE FLIGHTOPS_ENGINEER;

USE WAREHOUSE FLIGHTOPS_WH;

USE SCHEMA FLIGHTOPS.DEV_ISHITA;
```

These commands tell Snowflake which permissions, compute resources, and default schema to use for subsequent statements.

### `USE ROLE` — permissions

```sql
USE ROLE FLIGHTOPS_ENGINEER;
```

Snowflake uses role-based access control (RBAC). A role grants permissions to perform actions such as reading data, creating tables, or loading data.

Think of the role as answering:

**What am I allowed to do?**

### `USE WAREHOUSE` — compute

```sql
USE WAREHOUSE FLIGHTOPS_WH;
```

A Snowflake virtual warehouse provides compute resources for executing queries and other workloads.

Snowflake separates storage from compute:

- **Storage:** Where tables and their data are stored.
- **Compute:** The resources used to execute SQL and process data.

Think of the warehouse as answering:

**What compute resources will run my work?**

### `USE SCHEMA` — default object location

```sql
USE SCHEMA FLIGHTOPS.DEV_ISHITA;
```

Snowflake organizes objects using this hierarchy:

```text
Database
  └── Schema
       └── Objects (tables, views, file formats, etc.)
```

This command sets `FLIGHTOPS.DEV_ISHITA` as the current schema. Therefore, an unqualified object name such as `BTS_ONTIME_RAW` refers to an object in that schema when the command's context permits it.

Think of the schema as answering:

**Where should my objects be created or looked up by default?**

### Remember

| Command | Main purpose |
|---|---|
| `USE ROLE` | Permissions |
| `USE WAREHOUSE` | Compute resources |
| `USE SCHEMA` | Default object location |

---

## 4. Create a reusable CSV file format

```sql
CREATE FILE FORMAT IF NOT EXISTS ff_bts_csv
    TYPE = CSV
    PARSE_HEADER = TRUE
    FIELD_OPTIONALLY_ENCLOSED_BY = '"'
    COMPRESSION = AUTO;
```

### What is a file format?

A file format is a named Snowflake object that stores rules for interpreting data files.

It tells Snowflake how to read a file. It does not store the file's records.

### Is `ff_bts_csv` a built-in Snowflake format?

No. `ff_bts_csv` is a custom object name chosen by the person writing the SQL.

The name is a convention:

- `ff` = file format
- `bts` = BTS dataset
- `csv` = CSV file type

You could choose another valid name, such as `my_csv_format`. The important part is the definition, not the particular name.

### Understand each option

#### `CREATE FILE FORMAT IF NOT EXISTS`

```sql
CREATE FILE FORMAT IF NOT EXISTS ff_bts_csv
```

Creates the file format only if an object with that name does not already exist in the current schema.

**Important:** If the object already exists, this command does not update its settings. If you change the definition later, use an appropriate `ALTER FILE FORMAT` statement or deliberately recreate the object.

#### `TYPE = CSV`

```sql
TYPE = CSV
```

Tells Snowflake that the source files use comma-separated values.

Example:

```csv
FLIGHT_DATE,AIRLINE,ORIGIN,DESTINATION
2025-01-01,Delta,SLC,JFK
2025-01-02,United,LAX,ORD
```

#### `PARSE_HEADER = TRUE`

```sql
PARSE_HEADER = TRUE
```

Tells Snowflake to parse the first row as column names when using supported header-aware operations, including schema inference.

For example, Snowflake can identify `FLIGHT_DATE`, `AIRLINE`, `ORIGIN`, and `DESTINATION` as headers.

This setting is particularly relevant to `INFER_SCHEMA`. Do not assume it automatically removes a header row during every load configuration; header handling for `COPY INTO` should be configured and tested separately. For CSV loading, `SKIP_HEADER = 1` is a common option when the first row is a header.

#### `FIELD_OPTIONALLY_ENCLOSED_BY = '"'`

```sql
FIELD_OPTIONALLY_ENCLOSED_BY = '"'
```

Tells Snowflake that a field may be surrounded by double quotation marks.

Example:

```csv
AIRLINE,DESCRIPTION
Delta,"Delta Airlines, Inc."
```

The comma inside the quoted description is part of the field value, not a separator between two columns.

#### `COMPRESSION = AUTO`

```sql
COMPRESSION = AUTO
```

Asks Snowflake to automatically detect the compression method for supported compressed files. Compression can reduce file size and transfer costs.

### Why save a file format?

You can reuse the same named file format in multiple operations instead of repeating the CSV settings every time.

For example:

```sql
COPY INTO table_a
FROM @my_stage
FILE_FORMAT = (FORMAT_NAME = 'ff_bts_csv');
```

### Inspect the file format

```sql
SHOW FILE FORMATS IN SCHEMA FLIGHTOPS.DEV_ISHITA;

DESC FILE FORMAT ff_bts_csv;
```

- `SHOW FILE FORMATS` lists file formats in the schema.
- `DESC FILE FORMAT` displays the settings of a particular file format.

---

## 5. Infer the source structure with `INFER_SCHEMA()`

The next statement creates a table using a template generated from the staged files.

```sql
CREATE TABLE IF NOT EXISTS bts_ontime_raw
    USING TEMPLATE (
        SELECT ARRAY_AGG(
            OBJECT_CONSTRUCT(
                'column_name', column_name,
                'type', 'text',
                'nullable', true
            )
        )
        FROM TABLE(
            INFER_SCHEMA(
                LOCATION => '@FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/',
                FILE_FORMAT => 'ff_bts_csv',
                IGNORE_CASE => TRUE
            )
        )
    );
```

### What problem does this solve?

A source file may have many columns. Manually writing a `CREATE TABLE` statement for every column can be time-consuming and error-prone.

Snowflake can inspect staged files and infer their column names and data types. You can use that result to generate a table definition.

### A. `INFER_SCHEMA()`

```sql
INFER_SCHEMA(
    LOCATION => '@FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/',
    FILE_FORMAT => 'ff_bts_csv',
    IGNORE_CASE => TRUE
)
```

`INFER_SCHEMA()` is a Snowflake table function. It examines supported staged files and returns metadata about their columns, such as column names, inferred types, and nullability.

Its arguments:

| Argument | Purpose |
|---|---|
| `LOCATION` | Stage path containing the source files |
| `FILE_FORMAT` | File format rules to use when interpreting those files |
| `IGNORE_CASE` | Controls case handling for inferred column names |

The `=>` symbol is Snowflake's named-argument syntax. It associates a parameter name with the value being supplied.

The inferred output might conceptually look like this:

| COLUMN_NAME | TYPE | NULLABLE |
|---|---|---|
| FLIGHT_DATE | DATE | TRUE |
| AIRLINE | TEXT | TRUE |
| ORIGIN | TEXT | TRUE |
| DEPARTURE_DELAY | NUMBER | TRUE |

These are illustrative values, not a claim about the actual BTS files.

### B. `TABLE()`

```sql
FROM TABLE(INFER_SCHEMA(...))
```

`TABLE()` lets the result of a table function be used in the `FROM` clause as a table-like result.

This means the query can process the metadata returned by `INFER_SCHEMA()` just like rows from a table.

### C. `OBJECT_CONSTRUCT()`

```sql
OBJECT_CONSTRUCT(
    'column_name', column_name,
    'type', 'text',
    'nullable', true
)
```

`OBJECT_CONSTRUCT()` creates an object from key-value pairs.

For a column named `FLIGHT_DATE`, the result is conceptually:

```json
{
  "column_name": "FLIGHT_DATE",
  "type": "text",
  "nullable": true
}
```

Notice that `column_name` comes from the inferred metadata, but the type is explicitly set to `'text'`.

This is intentional: the table template will define the destination columns as text, even if schema inference identifies a more specific source type.

### Why load raw columns as text?

A raw ingestion layer often aims to preserve source values before applying business transformations.

For example:

| Source value | Raw representation |
|---|---|
| `2025-01-01` | `2025-01-01` |
| `150` | `150` |
| `12.75` | `12.75` |

Later, a transformation step can convert these values into `DATE`, `NUMBER`, or other appropriate data types.

This can make initial ingestion more tolerant of inconsistent source values. It does not eliminate every possible parsing or file-structure error.

### D. `ARRAY_AGG()`

```sql
ARRAY_AGG(OBJECT_CONSTRUCT(...))
```

`OBJECT_CONSTRUCT()` creates one object per inferred column. `ARRAY_AGG()` collects those objects into an array.

Conceptually:

```json
[
  {"column_name": "FLIGHT_DATE", "type": "text", "nullable": true},
  {"column_name": "AIRLINE", "type": "text", "nullable": true},
  {"column_name": "ORIGIN", "type": "text", "nullable": true}
]
```

The array is the structure needed by `USING TEMPLATE`.

### E. `USING TEMPLATE`

```sql
CREATE TABLE IF NOT EXISTS bts_ontime_raw
USING TEMPLATE (...)
```

`USING TEMPLATE` tells Snowflake to create the table using the column definitions supplied by the template expression.

The process is:

1. `INFER_SCHEMA()` examines staged files.
2. It returns column metadata.
3. `OBJECT_CONSTRUCT()` builds a definition for each column.
4. `ARRAY_AGG()` combines the definitions into an array.
5. `USING TEMPLATE` uses that array to create the table.

**Important:** `IF NOT EXISTS` does not refresh an existing table's schema. If the table already exists, Snowflake leaves its existing definition in place.

---

## 6. Load the records with `COPY INTO`

Creating the table does not load the source records. The next statement performs the actual ingestion.

```sql
COPY INTO BTS_ONTIME_RAW
FROM @FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/
FILE_FORMAT = (FORMAT_NAME = 'ff_bts_csv')
MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
ON_ERROR = ABORT_STATEMENT;
```

### A. `COPY INTO BTS_ONTIME_RAW`

Identifies the destination table that will receive the records.

### B. `FROM @...`

Identifies the staged location from which Snowflake reads the source files.

In this example, Snowflake reads files under the `bts/` path of the external stage.

### C. `FILE_FORMAT`

```sql
FILE_FORMAT = (FORMAT_NAME = 'ff_bts_csv')
```

Reuses the named file format created earlier. This keeps the file-reading configuration consistent.

### D. `MATCH_BY_COLUMN_NAME`

```sql
MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
```

Tells Snowflake to match source fields to target columns by column name, without treating differences in letter case as different names.

For example, source columns might be:

```text
AIRLINE,ORIGIN,DESTINATION
```

while target columns might be defined in another order:

```text
ORIGIN
DESTINATION
AIRLINE
```

Matching by name helps Snowflake map the fields correctly rather than relying on their positions.

This setting does not automatically resolve genuinely different column names or incompatible source and target structures.

### E. `ON_ERROR = ABORT_STATEMENT`

```sql
ON_ERROR = ABORT_STATEMENT
```

Controls what happens when Snowflake encounters an error while loading files.

| Setting | General behavior |
|---|---|
| `ABORT_STATEMENT` | Abort the COPY statement when a load error is encountered |
| `CONTINUE` | Skip problematic records and continue where possible |
| `SKIP_FILE` | Skip a file when it encounters a qualifying error |

For a learning exercise, aborting on errors makes problems visible instead of silently accepting a partial load.

### Important note about CSV headers

The file format uses `PARSE_HEADER = TRUE` for header-aware schema inference. For `COPY INTO`, explicitly consider the header-row behavior.

If each CSV file has one header row, a common configuration is:

```sql
COPY INTO BTS_ONTIME_RAW
FROM @FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/
FILE_FORMAT = (
    FORMAT_NAME = 'ff_bts_csv'
    SKIP_HEADER = 1
)
MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
ON_ERROR = ABORT_STATEMENT;
```

Check Snowflake's current documentation and test the exact file-format/load configuration before using it. In particular, verify that the header is not loaded as a data record and that the file-format options are compatible with the chosen column-matching mode.

---

## 7. Validate the load

A data engineer should validate an ingestion job instead of assuming that successful execution means the data is correct.

### A. Count the rows

```sql
SELECT COUNT(*)
FROM BTS_ONTIME_RAW;
```

Returns the number of rows currently in the table.

### B. Inspect sample records

```sql
SELECT *
FROM BTS_ONTIME_RAW
LIMIT 10;
```

Useful for checking whether the data looks as expected.

### C. Inspect the table definition

```sql
DESC TABLE BTS_ONTIME_RAW;
```

Displays the table's columns, data types, and other metadata.

Because the template explicitly assigned `TEXT`, the created columns should be text columns if this statement created the table successfully.

### D. Review the COPY result

After running `COPY INTO`, inspect its result rows. Snowflake reports information about files processed, rows loaded, and errors. Use that output to verify the operation.

You can also inspect load history using Snowflake's `COPY_HISTORY` table function when you need to investigate recent loads.

---

## 8. How this fits into the medallion architecture

This exercise is an example of loading data into a raw/landing layer.

A common medallion architecture has three layers:

| Layer | Purpose | Example work |
|---|---|---|
| Bronze | Preserve source data with minimal changes | Land raw BTS records |
| Silver | Clean and standardize data | Convert dates and numbers, handle invalid values, standardize fields |
| Gold | Prepare data for analytics | Create curated datasets, aggregations, and business metrics |

The exact implementation varies by organization. The important idea is to separate initial ingestion from cleaning and business transformations.

---

## 9. Key concepts to remember

| Concept | Meaning |
|---|---|
| External stage | A Snowflake reference to files in external storage |
| File format | A reusable set of file-reading rules |
| `INFER_SCHEMA()` | Inspects staged files and returns column metadata |
| `OBJECT_CONSTRUCT()` | Creates an object from key-value pairs |
| `ARRAY_AGG()` | Collects values into an array |
| `USING TEMPLATE` | Creates a table using supplied column definitions |
| `COPY INTO` | Loads staged data into a Snowflake table |
| Warehouse | Snowflake compute resources |
| Role | Permissions assigned through role-based access control |
| Schema | A namespace that organizes database objects |

---

## 10. Original workflow — annotated

This is the original workflow, with comments explaining each section.

```sql
-- 1. Inspect files in the external S3 stage
LIST @FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/;

-- 2. Set your working context
USE ROLE FLIGHTOPS_ENGINEER;
USE WAREHOUSE FLIGHTOPS_WH;
USE SCHEMA FLIGHTOPS.DEV_ISHITA;

-- 3. Define reusable CSV reading rules
CREATE FILE FORMAT IF NOT EXISTS ff_bts_csv
    TYPE = CSV
    PARSE_HEADER = TRUE
    FIELD_OPTIONALLY_ENCLOSED_BY = '"'
    COMPRESSION = AUTO;

-- 4. Infer the source columns and create a raw table template
CREATE TABLE IF NOT EXISTS bts_ontime_raw
USING TEMPLATE (
    SELECT ARRAY_AGG(
        OBJECT_CONSTRUCT(
            'column_name', column_name,
            'type', 'text',
            'nullable', true
        )
    )
    FROM TABLE(
        INFER_SCHEMA(
            LOCATION => '@FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/',
            FILE_FORMAT => 'ff_bts_csv',
            IGNORE_CASE => TRUE
        )
    )
);

-- 5. Load the staged records into the raw table
COPY INTO BTS_ONTIME_RAW
FROM @FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/
FILE_FORMAT = (FORMAT_NAME = 'ff_bts_csv')
MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
ON_ERROR = ABORT_STATEMENT;

-- 6. Validate the loaded data
SELECT COUNT(*) FROM BTS_ONTIME_RAW;

SELECT *
FROM BTS_ONTIME_RAW
LIMIT 10;

DESC TABLE BTS_ONTIME_RAW;
```

**Before running the original COPY statement:** confirm the CSV header handling as discussed in Section 6. The `PARSE_HEADER` setting used for schema inference should not be assumed to handle header rows in the load exactly as intended.

---

## 11. Knowledge check

Try answering these questions without looking back:

1. What is the difference between an external stage and a Snowflake table?
2. Is `ff_bts_csv` a built-in Snowflake object or a custom object name?
3. What does `PARSE_HEADER = TRUE` tell Snowflake?
4. What is the purpose of `INFER_SCHEMA()`?
5. Why are we assigning `'type', 'text'` in `OBJECT_CONSTRUCT()`?
6. What is the difference between `ARRAY_AGG()` and `OBJECT_CONSTRUCT()`?
7. Does `CREATE TABLE ... USING TEMPLATE` load the actual records?
8. What does `COPY INTO` do?
9. Why might `MATCH_BY_COLUMN_NAME` be useful?
10. Why should a data engineer validate row counts and sample records after a load?

### Suggested answers

1. A stage provides access to files; a table stores data inside Snowflake.
2. It is a custom name for a file format object.
3. It identifies the first row as column headers for header-aware operations such as schema inference.
4. It examines staged files and returns column metadata.
5. To define the raw destination columns as text rather than using the inferred types.
6. `OBJECT_CONSTRUCT()` creates one key-value object; `ARRAY_AGG()` collects objects or other values into an array.
7. No. It creates the table structure.
8. It loads data from staged files into a Snowflake table.
9. It maps fields by column name rather than relying on column order.
10. To check that the load completed and that the resulting data is plausible and correctly structured.

---

## 12. A useful next learning step

After understanding ingestion, the natural next step is learning how to transform raw data into a clean Silver layer.

Useful Snowflake SQL topics include:

- `CREATE TABLE AS SELECT` (CTAS)
- `TRY_TO_DATE()` and `TRY_TO_NUMBER()`
- `COALESCE()` for handling NULL values
- `CASE WHEN` for conditional transformations
- `ROW_NUMBER()` for identifying duplicate records
- `QUALIFY` for filtering window-function results

The overall progression is:

**Extract and load → Validate → Clean and standardize → Model for analytics.**

That is the foundation of a practical data engineering pipeline.
