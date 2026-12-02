-- A newer WMO code can be lower or NULL: numeric MAX is not a time ordering.
with files as materialized (
    select file_name,
        to_timestamp((xpath('/observations/@timestamp', raw_payload))[1]::text::bigint)
            as observation_timestamp_utc,
        xpath('/observations/station', raw_payload) as station_nodes
    from {{ source('bronze', 'raw_observations') }}
), stations as (
    select file_name, observation_timestamp_utc, unnest(station_nodes) as station
    from files
), extracted as (
    select file_name, observation_timestamp_utc,
        (xpath('/station/name/text()', station))[1]::text as station_name,
        nullif((xpath('/station/wmocode/text()', station))[1]::text, '')::integer
            as wmo_code
    from stations
), ranked as (
    select *, row_number() over (
        partition by station_name
        order by observation_timestamp_utc desc nulls last, file_name desc,
            wmo_code desc nulls last
    ) as version_rank
    from extracted
    where station_name in (
        'Tallinn-Harku', 'Jõhvi', 'Tartu-Tõravere', 'Pärnu', 'Kuressaare linn', 'Türi'
    )
)
select station_name, wmo_code, observation_timestamp_utc, file_name as source_file
from ranked
where version_rank = 1
