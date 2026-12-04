use role flightops_engineer;

create database if not exists flightops;
CREATE SCHEMA IF NOT EXISTS FLIGHTOPS.BRONZE;
CREATE SCHEMA IF NOT EXISTS FLIGHTOPS.SILVER;
CREATE SCHEMA IF NOT EXISTS FLIGHTOPS.GOLD;
create schema if not exists flightops.dev_ishita;
create schema if not exists flightops.dev_olena;

grant usage on database flightops to role flightops_reader;
grant usage on schema flightops.gold to role flightops_reader;

grant select on all tables in schema flightops.gold to role flightops_reader;
grant select on future tables in schema flightops.gold to role flightops_reader;
