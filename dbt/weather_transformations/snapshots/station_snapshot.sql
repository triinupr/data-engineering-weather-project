{% snapshot station_snapshot %}

{{
    config(
        target_schema='snapshots',
        unique_key='station_name',
        strategy='check',
        check_cols=['wmo_code']
    )
}}

select station_name, wmo_code
from {{ ref('stg_station_metadata') }}

{% endsnapshot %}
