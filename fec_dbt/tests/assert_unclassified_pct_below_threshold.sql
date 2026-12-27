-- Fails if more than 50% of contributions land in the 'Unclassified' sector bucket,
-- which would indicate the sector_keywords seed needs more coverage.
-- Returns 0 rows (pass) when the table is empty, since there's nothing to classify yet.

with stats as (

    select
        sum(case when sector = 'Unclassified' then 1 else 0 end)::numeric
            / nullif(count(*), 0) as unclassified_pct
    from {{ ref('int_contributions_by_sector') }}

)

select *
from stats
where unclassified_pct > 0.5
