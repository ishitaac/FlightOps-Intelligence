USE ROLE ACCOUNTADMIN;

CREATE ROLE IF NOT EXISTS FLIGHTOPS_ENGINEER;
CREATE ROLE IF NOT EXISTS FLIGHTOPS_READER;
grant role flightops_engineer to role sysadmin;
grant role flightops_reader to role flightops_engineer;

create warehouse if not exists flightops_wh
    warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = TRUE
    initially_suspended = TRUE;

create resource monitor flightops_rm with credit_quota = 100
    triggers on 75 percent do notify
            on 100 percent do suspend;
alter warehouse flightops_wh set resource_monitor = flightops_rm;

grant usage, operate on warehouse flightops_wh to role flightops_engineer;
grant usage on warehouse flightops_wh to role flightops_reader;
grant create database on account to role flightops_engineer;