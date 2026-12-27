-- This is the stage which snowflake uses to store the FILES.  files checked through this are still in s3 and haven't been loaded mayvbe
LIST @FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/;

USE ROLE FLIGHTOPS_ENGINEER;
USE WAREHOUSE FLIGHTOPS_WH;
--USE SCHEMA FLIGHTOPS.DEV_ISHITA;
USE SCHEMA FLIGHTOPS.BRONZE;

-- Tell snowflake how to read the file
create file format if not exists ff_bts_csv
    type = CSV
    parse_header = true
    field_optionally_enclosed_by = '"'
    compression = auto;

--Step: Create the table from the file itself

create table if not exists bts_ontime_raw
    using template(  --Create the table using the inferred structure
        select array_agg(object_construct(
            'COLUMN_NAME', column_name, 'TYPE', 'TEXT', 'NULLABLE', TRUE))
        from table(infer_schema( -- lets snowflake inspect the file. It examines files in a stage and identifies their structure.
            location => '@FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/',
            file_format => 'ff_bts_csv',
            ignore_case => true
        ))
    );
-- why from table before INFER_SCHEMA()
--INFER_SCHEMA() returns a table-like result.
-- TABLE() allows you to use the output of a table function in the FROM clause of a SQL query. Take the results returned by INFER_SCHEMA and treat them as a table that I can query.



COPY INTO BTS_ONTIME_RAW
  FROM @FLIGHTOPS.BRONZE.S3_BRONZE_STAGE/bts/
  FILE_FORMAT = (FORMAT_NAME = 'ff_bts_csv')
  MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
  ON_ERROR = ABORT_STATEMENT
  FORCE = FALSE;

SELECT month, COUNT(*) FROM BTS_ONTIME_RAW
group by month;

SELECT * FROM bts_ontime_raw limit 20;

-- delete data from dev_ishita

drop table if exists flightops.dev_ishita.bts_ontime_raw;


SHOW STAGES IN SCHEMA FLIGHTOPS.BRONZE;
DESC STAGE FLIGHTOPS.BRONZE.S3_BRONZE_STAGE;

SELECT * FROM FLIGHTOPS.BRONZE.BTS_ONTIME_RAW;
SELECT FILE_NAME, STATUS, ROW_COUNT, LAST_LOAD_TIME
FROM TABLE(
    FLIGHTOPS.INFORMATION_SCHEMA.COPY_HISTORY(
        TABLE_NAME => 'FLIGHTOPS.BRONZE.BTS_ONTIME_RAW',
        START_TIME => DATEADD(DAY, -30, CURRENT_TIMESTAMP())
    )
);

select * from flightops.information_schema.tables;